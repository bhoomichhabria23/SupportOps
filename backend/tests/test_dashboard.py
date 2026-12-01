import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest
from pymongo.errors import PyMongoError

from app.main import app
from app.routes import dashboard
from app.services import dashboard as dashboard_service
from app.services.dashboard import DashboardDataUnavailable, build_dashboard_data

pytestmark = pytest.mark.usefixtures("authenticated_agent")


def get_dashboard_response():
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/api/dashboard")

    return asyncio.run(request())


def live_records():
    return [
        {
            "ticket_id": "SUP-TEST-1",
            "customer_id": "customer-1",
            "customer_name": "Jordan Lee",
            "subject": "Payment question",
            "category": "Billing and Payments",
            "priority": "High",
            "status": "Open",
            "assigned_agent": "Avery Patel",
            "channel": "Web",
            "created_at": "2026-11-28T12:00:00+00:00",
            "first_response_at": "2026-11-28T13:00:00+00:00",
            "sla_status": "Within SLA",
        },
        {
            "ticket_id": "SUP-TEST-2",
            "customer_id": "customer-2",
            "customer_name": "Morgan Lee",
            "subject": "Cannot sign in",
            "category": "Account and Login",
            "priority": "Critical",
            "status": "In Progress",
            "assigned_agent": None,
            "channel": "Chat",
            "created_at": "2026-11-28T14:00:00+00:00",
            "first_response_at": None,
            "sla_status": "At Risk",
        },
    ]


def test_dashboard_aggregates_database_tickets_without_exposing_email():
    records = live_records()

    data = build_dashboard_data(
        records,
        now=datetime(2026, 11, 28, 16, tzinfo=timezone.utc),
    )

    assert data["data_source"] == "mongodb"
    assert data["total_tickets"] == len(records)
    assert data["metrics"]["open_tickets"] == 2
    assert data["metrics"]["sla_compliance_percent"] == 50
    assert sum(item["count"] for item in data["tickets_by_category"]) == 2
    assert [ticket["ticket_id"] for ticket in data["priority_queue"]] == [
        "SUP-TEST-2",
        "SUP-TEST-1",
    ]
    assert data["activity_feed"]
    assert data["recent_customers"]
    assert all("customer_email" not in customer for customer in data["recent_customers"])


def test_empty_database_returns_zero_metrics_and_empty_ticket_views():
    data = build_dashboard_data(
        [],
        now=datetime(2026, 11, 28, 16, tzinfo=timezone.utc),
    )

    assert data["total_tickets"] == 0
    assert data["metrics"]["open_tickets"] == 0
    assert data["metrics"]["average_first_response_minutes"] is None
    assert data["metrics"]["sla_compliance_percent"] is None
    assert data["tickets_by_category"] == []
    assert data["priority_queue"] == []
    assert data["activity_feed"] == []
    assert data["recent_customers"] == []
    assert all(month["count"] == 0 for month in data["volume_by_month"])


def test_dashboard_loader_reads_ticket_records_from_mongodb(monkeypatch):
    queries = []

    def find(query, projection):
        queries.append(query)
        return live_records()

    collection = SimpleNamespace(find=find)
    monkeypatch.setattr(dashboard_service, "database", SimpleNamespace(tickets=collection))

    data = dashboard_service.load_dashboard_data()

    assert data["total_tickets"] == 2
    assert data["data_source"] == "mongodb"
    assert queries == [{"$or": [{"data_source": "live"}, {"source": "manual"}]}]


def test_dashboard_loader_surfaces_database_failure(monkeypatch):
    def fail_to_load(*args, **kwargs):
        raise PyMongoError("database unavailable")

    collection = SimpleNamespace(find=fail_to_load)
    monkeypatch.setattr(dashboard_service, "database", SimpleNamespace(tickets=collection))

    with pytest.raises(DashboardDataUnavailable, match="database connection"):
        dashboard_service.load_dashboard_data()


def test_dashboard_endpoint_returns_database_metrics(monkeypatch):
    records = live_records()
    monkeypatch.setattr(
        dashboard,
        "load_dashboard_data",
        lambda: build_dashboard_data(records),
    )

    response = get_dashboard_response()

    assert response.status_code == 200
    assert response.json()["total_tickets"] == 2
