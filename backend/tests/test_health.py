import asyncio
from types import SimpleNamespace

import httpx
from pymongo.errors import PyMongoError

from app.main import app
from app.routes import health


def get_health_response():
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/api/health")

    return asyncio.run(request())


def test_health_endpoint_reports_database_connection(monkeypatch):
    monkeypatch.setattr(health, "database", SimpleNamespace(command=lambda _: {"ok": 1}))

    response = get_health_response()

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "connected",
        "application": "SupportOps",
    }


def test_health_endpoint_returns_service_unavailable_when_database_fails(monkeypatch):
    def fail_ping(_command):
        raise PyMongoError("unavailable")

    monkeypatch.setattr(health, "database", SimpleNamespace(command=fail_ping))

    response = get_health_response()

    assert response.status_code == 503
    assert response.json()["detail"] == "MongoDB is unavailable"
