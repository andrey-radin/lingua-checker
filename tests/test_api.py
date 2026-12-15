"""Smoke-тесты API."""
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.analysis.lexicon import Lexicon
from app.db import SessionLocal, engine, init_db
from app.main import app
from app.models import Scan
from app.scraper import site_scan
from app.services import references
from app.worker.__main__ import _maybe_schedule_scans


@pytest.fixture
async def client():
    await init_db()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as c:
            yield c
    finally:
        references.invalidate()
        await engine.dispose()


@pytest.mark.parametrize("ext", ["docx", "pdf"])
async def test_unreadable_document(client, ext):
    response = await client.post(
        "/api/v1/check_text/upload", files={"file": (f"broken.{ext}", b"incomplete")}
    )
    assert response.status_code == 400
    assert ext.upper() in response.json()["detail"]


async def test_health(client):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


async def test_upgrade_keeps_legacy_scan_and_is_repeatable():
    from app.db import _upgrade_scan_tables

    try:
        async with engine.begin() as connection:
            for table in ("scans", "pages", "violations"):
                await connection.exec_driver_sql(f"CREATE TABLE {table} (id TEXT PRIMARY KEY)")
                await connection.exec_driver_sql(f"INSERT INTO {table} VALUES ('old')")
            await _upgrade_scan_tables(connection)
            await _upgrade_scan_tables(connection)
            for table, field, expected in [("scans", "render_mode", "standard"),
                                           ("pages", "http_status", None), ("violations", "location", None),
                                           ("violations", "block_hash", None)]:
                rows = await connection.exec_driver_sql(f"SELECT id, {field} FROM {table}")
                assert rows.all() == [("old", expected)]
    finally:
        await engine.dispose()


async def test_schedule_waits_for_full_interval_after_completion(client):
    now = datetime.now(timezone.utc)
    async with SessionLocal() as session:
        for name, minutes in [("recent", 5), ("due", 65)]:
            session.add(Scan(
                id=name, url="https://example.test", status="partial" if name == "due" else "completed",
                render_mode="full",
                created_at=now - timedelta(hours=2), finished_at=now - timedelta(minutes=minutes),
                max_depth=1, max_pages=3, stats={"series_id": name, "rescan_hours": 1},
            ))
        await session.commit()
    await _maybe_schedule_scans()
    await _maybe_schedule_scans()
    scans = (await client.get("/api/v1/scans")).json()
    assert [s["stats"]["series_id"] for s in scans if s["status"] == "queued"] == ["due"]
    assert next(s for s in scans if s["status"] == "queued")["render_mode"] == "full"


async def test_unschedule_during_scan(client, monkeypatch):
    path = "/api/v1/scans"
    body = {"url": "https://example.test", "max_depth": 0, "rescan_hours": 1}
    scan_id = (await client.post(path, json=body)).json()["id"]
    path += f"/{scan_id}"
    async with SessionLocal() as session:
        job_id = (await session.get(Scan, scan_id)).job_id

    async def fetch(url, mode="standard"):
        await client.post(path + "/unschedule")
        return site_scan.FetchResult(url=url, ok=True, text="Проверка")

    monkeypatch.setattr(site_scan, "fetch_page_with_fallback", fetch)
    monkeypatch.setattr(site_scan.settings, "page_delay_s", 0)
    assert await site_scan.run_site_scan(scan_id, job_id, Lexicon()) == "completed"
    stats = (await client.get(path)).json()["stats"]
    assert stats["series_id"] == scan_id
    assert "rescan_hours" not in stats


async def test_scan_mode_and_page_diagnostics(client):
    from app.models import Page, Violation

    endpoint = "/api/v1/scans"
    body = {"url": "https://example.test", "render_mode": "invalid"}
    assert (await client.post(endpoint, json=body)).status_code == 422
    body["render_mode"] = "full"
    created = (await client.post(endpoint, json=body)).json()
    assert created["render_mode"] == "full"
    sid = created["id"]
    async with SessionLocal() as session:
        for i, location in enumerate(["form", "form", "footer"]):
            page = Page(scan_id=sid, url=f'https://example.test/{i}', http_status=200,
                        fetch_engine="browser", links_count=2, elapsed_ms=41)
            session.add(page)
            await session.flush()
            session.add(Violation(scan_id=sid, page_id=page.id, word="Email", normal_form="email",
                                  violation_type="foreign_word", location=location,
                                  block_hash="contact" if i < 2 else "different"))
        await session.commit()
    path = f"{endpoint}/{sid}"
    pages = (await client.get(path)).json()["pages"]
    assert pages[0]["http_status"] == 200 and pages[0]["elapsed_ms"] == 41
    group, = (await client.get(path + "/grouped")).json()
    assert group["locations"] == ["footer", "form"]
    assert group["count"] == group["page_count"] == 3
    assert group["repeated_blocks"] == 1 and group["repeated_pages"] == 2
    assert {v["location"] for v in (await client.get(path + "/violations")).json()} == {"form", "footer"}


async def test_template_detection_from_html_to_report(client, monkeypatch):
    from types import SimpleNamespace

    async def load_document(url, **kwargs):
        action = '/subscribe' if url.endswith('/blog') else '/contact'
        html = (f'<main>Наша компания <a href="/news">Новости</a> <a href="/blog">Блог</a></main>'
                f'<form action="{action}">Введите <input placeholder="Email"></form>')
        return SimpleNamespace(url=url, status=200, html_content=html)

    async def no_map(url):
        return []

    class TestSession:
        async def __aenter__(self):
            return SimpleNamespace(get=load_document)

        async def __aexit__(self, *args):
            pass

    monkeypatch.setattr(site_scan, 'FetcherSession', lambda **kwargs: TestSession())
    monkeypatch.setattr(site_scan, 'urls_from_sitemap', no_map)
    monkeypatch.setattr(site_scan.settings, 'page_delay_s', 0)
    body = {'url': 'https://example.test', 'render_mode': 'fast', 'max_pages': 3}
    sid = (await client.post('/api/v1/scans', json=body)).json()['id']
    async with SessionLocal() as db:
        job_id = (await db.get(Scan, sid)).job_id
    assert await site_scan.run_site_scan(sid, job_id, Lexicon()) == 'completed'
    groups = (await client.get(f'/api/v1/scans/{sid}/grouped')).json()
    email = next(g for g in groups if g['normal_form'] == 'email')
    assert (email['count'], email['page_count'], email['repeated_pages']) == (3, 3, 2)


async def test_check_text(client):
    r = await client.post(
        "/api/v1/check_text", json={"text": "Sale great prices."}
    )
    assert r.status_code == 200
    data = r.json()
    assert data["findings_count"] > 0
    assert any(f["word"].lower() == "great" for f in data["findings"])


async def test_dictionaries_seeded(client):
    r = await client.get("/api/v1/dictionaries")
    assert r.status_code == 200
    data = r.json()
    assert len(data["dictionaries"]) == 13  # OFFICIAL_DICTIONARIES в app/db.py


@pytest.mark.parametrize("control", ["pause", "stop"])
async def test_scan_follows_links_and_counts_pending_pages(client, monkeypatch, control):
    root = "https://example.test"
    path = "/api/v1/scans"
    scan_id = (await client.post(path, json={"url": root})).json()["id"]
    path += f"/{scan_id}"
    async with SessionLocal() as session:
        job_id = (await session.get(Scan, scan_id)).job_id

    async def sitemap(url):
        return []

    async def fetch(url, mode="standard"):
        if url == root + "/a":
            await client.post(f"{path}/{control}")
        links = {
            root: [root + "/a", root + "/b", root + "/a"],
            root + "/b": [root, root + "/deep"],
        }
        return site_scan.FetchResult(
            url=url, ok=True, text="Купить товары great", links=links.get(url, [])
        )

    monkeypatch.setattr(site_scan, "urls_from_sitemap", sitemap)
    monkeypatch.setattr(site_scan, "fetch_page_with_fallback", fetch)
    monkeypatch.setattr(site_scan.settings, "page_delay_s", 0.01)
    monkeypatch.setattr(site_scan.settings, "max_concurrency", 1)
    result = await site_scan.run_site_scan(scan_id, job_id, Lexicon())
    assert result == {"pause": "paused", "stop": "stopped"}[control]
    data = (await client.get(path)).json()
    assert data["stats"]["pages_processed"] == len(data["pages"]) == 3
    assert data["stats"]["total_violations"] == 3
    assert data["stats"]["queue_size"] == 1

    await client.post(path + "/resume")
    assert await site_scan.run_site_scan(scan_id, job_id, Lexicon()) == "completed"
    data = (await client.get(path)).json()
    assert data["stats"]["pages_processed"] == len(data["pages"]) == 4
    assert data["stats"]["total_violations"] == 4
    assert {p["url"] for p in data["pages"]} == {root + s for s in ("", "/a", "/b", "/deep")}
