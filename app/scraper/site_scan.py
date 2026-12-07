"""Скрапер сайтов на Scrapling.

Стратегия fetch:
1. AsyncFetcher (curl_cffi, TLS-фингерпринт браузера) — быстро, для статики.
2. StealthyFetcher (патченый Chromium) — fallback для JS-сайтов и блокировок.

BFS-обход с лимитами глубины/страниц. Каждая страница обрабатывается в своей
AsyncSession (SQLAlchemy-сессии не потокобезопасны). Состояние краулера
хранится в scans.crawler_state — переживает рестарт.
"""
import asyncio
import hashlib
import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.engine import analyze_text
from app.config import settings
from app.db import SessionLocal
from app.models import Job, Page, Scan, Violation
from app.services import references

logger = logging.getLogger(__name__)

_TEXT_IGNORE_TAGS = ("script", "style", "noscript", "template", "svg", "iframe")

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


# ---------------------------------------------------------------------------
# URL-фильтры
# ---------------------------------------------------------------------------
def is_excluded_url(url: str) -> bool:
    parsed = urlparse(url)
    path = parsed.path.lower()
    query = parsed.query.lower()

    if re.search(r"^/(en|eng|us|uk|de|fr|es|it|ja|zh|cn)(/|$)", path):
        return True
    if re.search(r"/(en|eng|us|uk|de|fr|es|it|ja|zh|cn)/", path):
        return True

    technical_paths = [
        r"/(filter|apply|sort)(/|$|\?)",
        r"/search(/|$)",
        r"/(cart|checkout|order)(/|$)",
        r"/(login|logout|signin|signup|register|auth|oauth|sso)(/|$)",
        r"/(account|profile|dashboard|cabinet|lk)(/|$)",
        r"/(ajax|api|graphql|rest|rpc)(/|$)",
        r"/(admin|wp-admin|cms|backend|panel)(/|$)",
        r"\.(xml|json|pdf|zip|docx?|xlsx?|csv|gz|jpe?g|png|gif|svg|ico|woff2?|ttf|eot|css|js)(\?|$)",
        r"/(sitemap|robots|favicon|manifest)[\./$]",
    ]
    if any(re.search(p, path) for p in technical_paths):
        return True

    technical_query = [
        r"(sort|filter|order_by|currency|compare|wishlist)=",
        r"PAGEN_\d",
        r"(page|p)=\d",
        r"session(id)?=",
        r"token=",
        r"_=\d",
    ]
    return any(re.search(p, query) for p in technical_query)


def is_russian_text(text: str) -> bool:
    """Доля кириллицы среди букв ≥ 20% (или >100 кирилл. символов)."""
    if not text:
        return False
    cyr = len(re.findall(r"[Ѐ-ӿ]", text))
    if cyr > 100:
        return True
    letters = len(re.findall(r"[a-zA-ZЀ-ӿ]", text))
    return letters > 0 and cyr / letters > 0.2


# ---------------------------------------------------------------------------
# Fetch-слой
# ---------------------------------------------------------------------------
@dataclass
class FetchResult:
    url: str
    ok: bool
    status_code: int = 0
    text: str = ""
    links: list[str] = field(default_factory=list)
    engine: str = "http"
    error: str | None = None


async def _extract_text_and_links(response) -> tuple[str, list[str]]:
    try:
        text = str(
            response.get_all_text(
                separator=" ",
                strip=True,
                ignore_tags=_TEXT_IGNORE_TAGS,
                valid_values=True,
            )
        )
    except Exception:
        try:
            parts = response.css("body").get_all_text(
                separator=" ", strip=True, ignore_tags=_TEXT_IGNORE_TAGS
            )
            text = str(parts)
        except Exception:
            text = ""

    links: list[str] = []
    try:
        for a in response.css("a"):
            try:
                href = a.attrib.get("href")
            except Exception:
                href = None
            if href and not href.lower().startswith(("javascript:", "mailto:", "tel:", "#")):
                links.append(response.urljoin(href))
    except Exception as e:
        logger.debug("link extraction failed: %s", e)
    return text, links


async def fetch_page(url: str, stealth: bool = False) -> FetchResult:
    try:
        if stealth:
            from scrapling.fetchers import StealthyFetcher

            resp = await StealthyFetcher.async_fetch(
                url, timeout=int(settings.fetch_timeout_s * 1000)
            )
        else:
            from scrapling.fetchers import AsyncFetcher

            resp = await AsyncFetcher.get(
                url,
                timeout=settings.fetch_timeout_s,
                headers={"User-Agent": _UA},
            )
        status = getattr(resp, "status", 0) or 0
        if status >= 400:
            return FetchResult(
                url=url, ok=False, status_code=status,
                engine="stealth" if stealth else "http",
            )
        text, links = await _extract_text_and_links(resp)
        return FetchResult(
            url=url, ok=True, status_code=status, text=text, links=links,
            engine="stealth" if stealth else "http",
        )
    except Exception as e:
        return FetchResult(
            url=url, ok=False, error=str(e),
            engine="stealth" if stealth else "http",
        )


async def fetch_page_with_fallback(url: str) -> FetchResult:
    res = await fetch_page(url, stealth=False)
    needs_stealth = (
        not res.ok
        or (res.ok and len(res.text.strip()) < 200 and settings.stealth_fallback)
    )
    if needs_stealth and settings.stealth_fallback:
        res2 = await fetch_page(url, stealth=True)
        if res2.ok and len(res2.text) > len(res.text):
            return res2
        if not res.ok:
            return res2
    return res


# ---------------------------------------------------------------------------
# Sitemap
# ---------------------------------------------------------------------------
async def urls_from_sitemap(start_url: str) -> list[str]:
    parsed = urlparse(start_url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    sitemap_urls: list[str] = []
    try:
        async with httpx.AsyncClient(
            timeout=10, verify=True, headers={"User-Agent": _UA}, follow_redirects=True
        ) as c:
            r = await c.get(f"{base}/robots.txt")
            if r.status_code == 200:
                sitemap_urls += re.findall(r"(?im)^sitemap:\s*(\S+)", r.text)
    except Exception:
        pass
    if not sitemap_urls:
        sitemap_urls = [f"{base}/sitemap.xml"]

    found: set[str] = set()
    try:
        async with httpx.AsyncClient(
            timeout=20, verify=True, headers={"User-Agent": _UA}, follow_redirects=True
        ) as c:
            for s_url in sitemap_urls[:5]:
                try:
                    r = await c.get(s_url)
                    if r.status_code != 200:
                        continue
                    locs = re.findall(r"<loc>\s*([^<]+?)\s*</loc>", r.text)
                    # sitemap index: дочерние карты
                    if "<sitemap>" in r.text:
                        for sub in locs[:20]:
                            try:
                                r2 = await c.get(sub.strip())
                                if r2.status_code == 200:
                                    found.update(
                                        x.strip()
                                        for x in re.findall(r"<loc>\s*([^<]+?)\s*</loc>", r2.text)
                                    )
                            except Exception:
                                continue
                    else:
                        found.update(x.strip() for x in locs)
                except Exception as e:
                    logger.debug("sitemap %s failed: %s", s_url, e)
    except Exception as e:
        logger.warning("sitemap fetch failed: %s", e)

    return [
        u for u in found
        if urlparse(u).netloc == parsed.netloc and not is_excluded_url(u)
    ]


# ---------------------------------------------------------------------------
# Обработка одной страницы (своя сессия БД)
# ---------------------------------------------------------------------------
@dataclass
class PageOutcome:
    url: str
    depth: int
    ok: bool
    status_code: int = 0
    text_len: int = 0
    links: list[str] = field(default_factory=list)
    engine: str = "http"
    error: str | None = None
    violations_count: int = 0


async def process_one_page(
    scan_id: str,
    url: str,
    depth: int,
    max_depth: int,
    base_domain: str,
    lexicon,
) -> PageOutcome:
    """Fetch + анализ + запись в БД. Возвращает исход для главного цикла."""
    await asyncio.sleep(settings.page_delay_s)
    res = await fetch_page_with_fallback(url)

    page_status = "ok" if res.ok else ("blocked" if res.status_code >= 400 else "error")
    text = res.text if res.ok else ""
    content_hash = (
        hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest() if text else None
    )

    violations_count = 0
    page_id = str(uuid.uuid4())

    async with SessionLocal() as s:
        # Дедуп: URL мог быть вставлен при resume/гонке
        exists = (
            await s.execute(
                select(Page.id).where(Page.scan_id == scan_id, Page.url == url)
            )
        ).scalar_one_or_none()
        if exists is None:
            page = Page(
                id=page_id,
                scan_id=scan_id,
                url=url,
                depth=depth,
                status=page_status,
                content_hash=content_hash,
                text_length=len(text),
            )
            s.add(page)

            if text and page_status == "ok" and is_russian_text(text):
                findings = analyze_text(
                    text,
                    lexicon,
                    exceptions=references.get_exceptions(),
                    trademarks=references.get_trademarks(),
                )
                if findings:
                    s.add_all(
                        Violation(
                            id=str(uuid.uuid4()),
                            scan_id=scan_id,
                            page_id=page_id,
                            word=f.word,
                            normal_form=f.normal_form,
                            violation_type=f.violation_type,
                            confidence=f.confidence,
                            norm_ref=f.norm_ref,
                            context=f.context[:1000],
                        )
                        for f in findings
                    )
                    violations_count = len(findings)
            await s.commit()

    # Собираем ссылки только если можно углубляться
    links: list[str] = []
    if res.ok and depth < max_depth:
        for link in res.links:
            link = link.split("#")[0].rstrip("/")
            if urlparse(link).netloc == base_domain and not is_excluded_url(link):
                links.append(link)

    return PageOutcome(
        url=url,
        depth=depth,
        ok=res.ok,
        status_code=res.status_code,
        text_len=len(text),
        links=links,
        engine=res.engine,
        error=res.error,
        violations_count=violations_count,
    )


# ---------------------------------------------------------------------------
# Главный цикл
# ---------------------------------------------------------------------------
async def _scan_status(scan_id: str) -> str:
    async with SessionLocal() as s:
        st = await s.execute(select(Scan.status).where(Scan.id == scan_id))
        return st.scalar_one_or_none() or "failed"


async def _persist_progress(
    scan_id: str, job_id: str, stats: dict, state: dict | None = None
) -> None:
    async with SessionLocal() as s:
        scan = await s.get(Scan, scan_id)
        if scan:
            scan.stats = dict(stats)
            if state is not None:
                scan.crawler_state = state
        job = await s.get(Job, job_id)
        if job:
            job.progress = dict(stats)
            job.updated_at = datetime.now(timezone.utc)
        await s.commit()


async def run_site_scan(scan_id: str, job_id: str, lexicon) -> str:
    """Полный цикл сканирования. Возвращает финальный статус."""
    async with SessionLocal() as s:
        scan = await s.get(Scan, scan_id)
        if scan is None:
            raise ValueError(f"scan {scan_id} not found")
        start_url = scan.url
        max_depth = scan.max_depth
        max_pages = scan.max_pages
        prev_state = scan.crawler_state or {}
        prev_stats = scan.stats or {}

    base_domain = urlparse(start_url).netloc

    visited: set[str] = set(prev_state.get("visited", []))
    queue: list[list] = [list(x) for x in prev_state.get("queue", [])]
    processed = int(prev_stats.get("pages_processed", 0))
    total_violations = int(prev_stats.get("total_violations", 0))

    stats = {
        "pages_processed": processed,
        "total_violations": total_violations,
        "queue_size": len(queue),
        "status_detail": "running",
    }
    # служебные ключи серии автопроверки не должны затираться прогрессом
    for k in ("rescan_hours", "series_id"):
        if prev_stats.get(k) is not None:
            stats[k] = prev_stats[k]

    async with SessionLocal() as s:
        scan = await s.get(Scan, scan_id)
        scan.status = "running"
        if not scan.started_at:
            scan.started_at = datetime.now(timezone.utc)
        await s.commit()

    sem = asyncio.Semaphore(settings.max_concurrency)
    pending: set[asyncio.Task] = set()
    final_status: str | None = None
    since_save = 0

    # Sitemap-first
    if not queue and max_depth > 0:
        try:
            sm = await urls_from_sitemap(start_url)
            stats["total_discovered"] = len(sm)
            for u in sm[:max_pages]:
                queue.append([u, 0])
            logger.info("scan %s: %d urls from sitemap", scan_id, len(sm))
        except Exception as e:
            logger.warning("scan %s: sitemap failed: %s", scan_id, e)
    if not queue:
        queue.append([start_url, 0])

    async def check_control() -> str | None:
        st = await _scan_status(scan_id)
        if st == "stop_requested":
            return "stopped"
        if st == "pause_requested":
            return "paused"
        return None

    while (queue or pending) and processed < max_pages:
        ctl = await check_control()
        if ctl:
            final_status = ctl
            break

        while (
            queue
            and len(pending) < settings.max_concurrency * 2
            and processed + len(pending) < max_pages
        ):
            url, depth = queue.pop(0)
            if url not in visited:
                visited.add(url)
                pending.add(
                    asyncio.create_task(
                        _bounded_process(scan_id, url, depth, max_depth, base_domain, lexicon, sem=sem)
                    )
                )

        if not pending:
            break

        done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
        new_links: list[tuple[str, int]] = []
        for t in done:
            try:
                out: PageOutcome = t.result()
            except Exception as e:
                logger.error("scan %s: page task failed: %s", scan_id, e)
                continue
            processed += 1
            total_violations += out.violations_count
            stats["pages_processed"] = processed
            stats["total_violations"] = total_violations
            stats["last_url"] = out.url
            stats["queue_size"] = len(queue) + len(pending)
            if out.ok and out.depth < max_depth:
                for link in out.links:
                    if link not in visited:
                        visited.add(link)
                        new_links.append((link, out.depth + 1))
        queue.extend([list(x) for x in new_links])

        since_save += len(done)
        if since_save >= 10:
            await _persist_progress(
                scan_id, job_id, stats,
                state={"visited": sorted(visited), "queue": queue},
            )
            since_save = 0

    if pending:
        await asyncio.gather(*pending, return_exceptions=True)

    if final_status is None:
        final_status = (await check_control()) or "completed"

    await _persist_progress(
        scan_id,
        job_id,
        {**stats, "status_detail": final_status},
        state={"visited": sorted(visited), "queue": queue},
    )

    async with SessionLocal() as s:
        scan = await s.get(Scan, scan_id)
        scan.status = final_status
        if final_status in ("completed", "stopped", "failed"):
            scan.finished_at = datetime.now(timezone.utc)
        scan.stats = {**stats, "status_detail": final_status}
        await s.commit()

    logger.info(
        "scan %s: %s (%d pages, %d violations)",
        scan_id, final_status, processed, total_violations,
    )
    return final_status


async def _bounded_process(*args, sem: asyncio.Semaphore):
    async with sem:
        return await process_one_page(*args)
