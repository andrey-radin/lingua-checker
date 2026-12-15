"""Контрольный обход через локальный ASGI API без запуска сервера и воркера.

python scripts/qa_site_coverage.py http://127.0.0.1:8080 --mode fast -o report.json
"""
import argparse
import asyncio
import json
import math
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch
from urllib.robotparser import RobotFileParser

import httpx

REFUSALS = {401, 403, 407, 429, 451}
SCANS = '/api/v1/scans'


def read_lexicon(database_url: str):
    from app.analysis.lexicon import Lexicon

    lexicon = Lexicon()
    prefix = 'sqlite+aiosqlite:///'
    if database_url.startswith(prefix):
        path = Path(database_url.removeprefix(prefix).partition('?')[0]).resolve()
        if path.is_file():
            try:
                with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
                    lexicon.reload_from(db.execute(
                        'SELECT normal_form, source_dict, is_foreign FROM lexicon'
                    ))
            except sqlite3.Error as exc:
                print(f'Лексикон недоступен: {exc}', file=sys.stderr)
    return lexicon


async def crawl(api, scan_id, job_id, lexicon, result):
    from app.scraper import site_scan

    robots = RobotFileParser()
    process = site_scan.process_one_page

    async def stop(url, reason):
        if not result.get('stop_reason'):
            result.update(stop_reason=reason, stop_url=url)
            (await api.post(f'{SCANS}/{scan_id}/stop')).raise_for_status()

    async def guard(request):
        url = str(request.url)
        if robots.mtime() and not robots.can_fetch('*', url):
            await stop(url, 'robots_disallow')
        if result.get('stop_reason'):
            raise RuntimeError('Обход остановлен')

    async def observe(response):
        if response.status_code in REFUSALS:
            await stop(str(response.url), f'http_{response.status_code}')
        elif response.url.path == '/robots.txt' and response.status_code == 200:
            await response.aread()
            robots.parse(response.text.splitlines())

    def sitemap_client(**kwargs):
        return httpx.AsyncClient(**kwargs, event_hooks={'request': [guard], 'response': [observe]})

    async def checked_page(scan_id, url, depth, lexicon, mode):
        if robots.mtime() and not robots.can_fetch('*', url):
            await stop(url, 'robots_disallow')
        # При concurrency=1 в пакете всё равно могут быть две страницы.
        if result.get('stop_reason'):
            page = site_scan.Page(scan_id=scan_id, url=url, depth=depth, status='skipped',
                                  skipped_reason='not_requested', text_length=0)
            return site_scan.PageOutcome(page, [])
        result['current_url'] = url
        outcome = await process(scan_id, url, depth, lexicon, mode)
        del result['current_url']
        page = outcome.page
        if page.status == 'blocked' or page.http_status in REFUSALS:
            await stop(url, page.skipped_reason or 'blocked')
        return outcome

    # Ограничиваем перехват запросов модулем сканера, не затрагивая клиент API.
    client = SimpleNamespace(AsyncClient=sitemap_client, TimeoutException=httpx.TimeoutException,
                             ConnectTimeout=httpx.ConnectTimeout)
    with patch.object(site_scan, 'httpx', client), patch.object(site_scan, 'process_one_page', checked_page):
        await site_scan.run_site_scan(scan_id, job_id, lexicon)


async def collect(api, path, result, *, include_findings=False):
    detail = (await api.get(path)).raise_for_status().json()
    groups = (await api.get(path + '/grouped')).raise_for_status().json()
    rows = (await api.get(path + '/violations', params={'limit': 20000})).raise_for_status().json()
    counts = defaultdict(Counter)
    findings = defaultdict(list)
    for row in rows:
        counts[row['page_url']][row['normal_form'], row['violation_type']] += 1
        if include_findings:
            findings[row['page_url']].append({
                key: row[key] for key in ('word', 'normal_form', 'violation_type', 'location', 'context')
            })
    pages = [p for p in detail['pages'] if p['skipped_reason'] != 'not_requested']
    stats = detail['stats']
    unrequested = len(detail['pages']) - len(pages)
    if unrequested:
        for key in ('pages_processed', 'pages_loaded', 'pages_skipped'):
            stats[key] -= unrequested
        stats['last_url'] = result['stop_url']
        stats['limit_reached'] = False
    for page in pages:
        del page['id']
        if include_findings:
            page['findings'] = findings[page['url']]
        page['loaded'] = page['status'] in ('ok', 'skipped') or page['skipped_reason'] == 'analysis_error'
        page['groups'] = [
            {'normal_form': form, 'violation_type': kind, 'count': count}
            for (form, kind), count in counts[page['url']].most_common()
        ]
    total = sum(p['violations_count'] for p in pages)
    result.update(api_status=detail['status'], pages=pages, stats=stats,
                  pages_loaded=sum(p['loaded'] for p in pages), groups=groups,
                  groups_truncated=sum(g['count'] for g in groups) < total,
                  page_groups_truncated=len(rows) < total)


async def check_site(api, url, args, lexicon):
    from app.db import SessionLocal
    from app.models import Scan

    started = monotonic()
    result = {'url': url, 'pages': [], 'groups': []}
    try:
        body = {'url': url, 'max_pages': args.limit, 'render_mode': args.mode}
        scan_id = (await api.post(SCANS, json=body)).raise_for_status().json()['id']
        path = f'{SCANS}/{scan_id}'
        async with SessionLocal() as session:
            job_id = (await session.get(Scan, scan_id)).job_id
        try:
            async with asyncio.timeout(args.timeout):
                await crawl(api, scan_id, job_id, lexicon, result)
        except TimeoutError:
            result['stop_reason'] = 'timeout'
            result['stop_url'] = result.pop('current_url', url)
            (await api.post(path + '/stop')).raise_for_status()
        await collect(api, path, result, include_findings=args.include_findings)
        result['status'] = 'stopped' if result.get('stop_reason') else result['api_status']
    except Exception as exc:
        result.update(status='error', error=f'{type(exc).__name__}: {exc}')
    result['elapsed_ms'] = round((monotonic() - started) * 1000)
    return result


async def run(args, db_path):
    from app.config import settings

    # app.db создаёт engine при импорте. Сначала переключаем настройки процесса.
    source = settings.database_url
    settings.database_url = f'sqlite+aiosqlite:///{db_path.as_posix()}'
    settings.max_concurrency = 1
    # Оставляем время на карту сайта, задержки и два этапа загрузки каждой страницы.
    settings.fetch_timeout_s = min(settings.fetch_timeout_s, max(1.0, (args.timeout - 10) / (2 * args.limit)))
    from app.db import engine, init_db
    from app.main import app

    if engine.url.database != db_path.as_posix():
        raise RuntimeError('Не удалось изолировать SQLite')
    try:
        await init_db()
        lexicon = read_lexicon(source)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://qa') as api:
            sites = [await check_site(api, url, args, lexicon) for url in args.urls]
        return {'limit': args.limit, 'mode': args.mode, 'timeout_s': args.timeout,
                'fetch_timeout_s': settings.fetch_timeout_s,
                'lexicon_words': lexicon.total_words, 'sites': sites}
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('urls', nargs='+')
    parser.add_argument('--limit', type=int, default=3, help='Страниц на сайт (по умолчанию 3)')
    parser.add_argument('--mode', choices=('fast', 'standard', 'full'), default='standard')
    parser.add_argument('--timeout', type=float, default=60, help='Секунд на обход сайта (60)')
    parser.add_argument('--include-findings', action='store_true',
                        help='Добавить контекст каждого вхождения для ручной разметки (до 20 000 на сайт)')
    parser.add_argument('-o', '--output', '--json', type=Path, help='Новый JSON-файл (иначе stdout)')
    args = parser.parse_args()
    if not 1 <= args.limit <= 500 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error('Нужны --limit от 1 до 500 и положительный --timeout')
    if args.output and args.output.exists():
        parser.error('Файл отчёта уже существует')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with TemporaryDirectory(prefix='lingua-qa-') as folder:
        report = asyncio.run(run(args, Path(folder) / 'qa.db'))
    text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        with args.output.open('x', encoding='utf-8') as out:
            out.write(text)
    else:
        sys.stdout.buffer.write(text.encode('utf-8'))


if __name__ == '__main__':
    main()
