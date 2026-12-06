"""Smoke-тесты API."""
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
async def client():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


async def test_health(client):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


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
