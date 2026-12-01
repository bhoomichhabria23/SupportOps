import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from bson import ObjectId

from app.main import app
from app.routes import agent_workspace as agent_routes
from app.routes import customer as customer_routes
from app.services import agent_ai, agent_workspace

pytestmark = pytest.mark.usefixtures("authenticated_agent")


class FakeCursor(list):
    def sort(self, key, direction=1):
        return FakeCursor(
            sorted(self, key=lambda document: document.get(key, ""), reverse=direction < 0)
        )


class FakeCollection:
    def __init__(self, documents=None):
        self.documents = list(documents or [])

    def find(self, query=None, projection=None):
        query = query or {}
        return FakeCursor(
            document
            for document in self.documents
            if self.matches(document, query)
        )

    def find_one(self, query, projection=None):
        return next(
            (
                document
                for document in self.documents
                if self.matches(document, query)
            ),
            None,
        )

    @classmethod
    def matches(cls, document, query):
        for key, value in query.items():
            if key == "$or":
                if not any(cls.matches(document, branch) for branch in value):
                    return False
            elif isinstance(value, dict) and "$ne" in value:
                if document.get(key) == value["$ne"]:
                    return False
            elif document.get(key) != value:
                return False
        return True

    def insert_one(self, document):
        stored = document.copy()
        stored["_id"] = ObjectId()
        self.documents.append(stored)
        return SimpleNamespace(inserted_id=stored["_id"])

    def update_one(self, query, update):
        document = self.find_one(query)
        if document is None:
            return SimpleNamespace(matched_count=0)
        document.update(update.get("$set", {}))
        return SimpleNamespace(matched_count=1)


def api_request(method, path, json=None):
    async def send():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, json=json)

    return asyncio.run(send())


def sample_records(now):
    return [
        {
            "ticket_id": "SUP-TEST-1",
            "subject": "Urgent payment issue",
            "customer_name": "Jordan Lee",
            "customer_id": "CUS-1",
            "status": "Open",
            "priority": "Critical",
            "category": "Billing and Payments",
            "assigned_agent": "Avery Patel",
            "created_at": (now - timedelta(hours=3.5)).isoformat(),
            "first_response_at": "",
        },
        {
            "ticket_id": "SUP-TEST-2",
            "subject": "Login issue",
            "customer_name": "Morgan Lee",
            "customer_id": "CUS-2",
            "status": "Open",
            "priority": "High",
            "category": "Account and Login",
            "assigned_agent": "",
            "created_at": (now - timedelta(hours=6)).isoformat(),
            "first_response_at": "",
        },
        {
            "ticket_id": "SUP-TEST-3",
            "subject": "Resolved delivery issue",
            "customer_name": "Casey Nguyen",
            "customer_id": "CUS-3",
            "status": "Resolved",
            "priority": "Medium",
            "category": "Orders and Delivery",
            "assigned_agent": "Avery Patel",
            "created_at": (now - timedelta(hours=30)).isoformat(),
            "resolved_at": (now - timedelta(hours=4)).isoformat(),
            "first_response_at": (now - timedelta(hours=28)).isoformat(),
        },
    ]


def test_agent_records_are_loaded_from_mongodb(monkeypatch):
    records = sample_records(datetime(2026, 11, 28, 16, tzinfo=timezone.utc))
    queries = []

    def find(query, projection):
        queries.append(query)
        return records

    collection = SimpleNamespace(find=find)
    monkeypatch.setattr(agent_workspace, "database", SimpleNamespace(tickets=collection))

    assert agent_workspace.load_agent_records() == records
    assert queries == [{"$or": [{"data_source": "live"}, {"source": "manual"}]}]


def test_agent_overview_counts_owned_urgent_pending_and_sla_tickets():
    now = datetime(2026, 11, 28, 16, tzinfo=timezone.utc)

    overview = agent_workspace.build_agent_overview(
        sample_records(now),
        "Avery Patel",
        now,
    )

    assert overview["metrics"] == {
        "assigned_tickets": 1,
        "urgent_cases": 2,
        "pending_responses": 2,
        "sla_alerts": 2,
    }
    assert [ticket["ticket_id"] for ticket in overview["priority_queue"]] == [
        "SUP-TEST-2",
        "SUP-TEST-1",
    ]


def test_sla_switches_from_first_response_to_resolution_target_after_reply():
    now = datetime(2026, 11, 28, 16, tzinfo=timezone.utc)
    ticket = sample_records(now)[0]
    ticket["first_response_at"] = (now - timedelta(hours=3)).isoformat()

    result = agent_workspace.build_sla_ticket(ticket, now)

    assert result["sla_stage"] == "resolution"
    assert result["sla_status"] == "Breached"
    assert result["resolution_target_hours"] == 2
    assert result["remaining_seconds"] == 0


def test_sla_uses_configured_first_response_and_priority_resolution_targets():
    now = datetime(2026, 11, 28, 16, tzinfo=timezone.utc)
    ticket = sample_records(now)[0]
    ticket["priority"] = "High"
    ticket["first_response_at"] = (now - timedelta(hours=2)).isoformat()

    result = agent_workspace.build_sla_ticket(
        ticket,
        now,
        {"first_response_hours": 2, "high": 8},
    )

    assert result["first_response_sla_status"] == "Met"
    assert result["first_response_target_hours"] == 2
    assert result["resolution_target_hours"] == 8
    assert result["sla_status"] == "Within SLA"
    assert result["remaining_seconds"] == int(timedelta(hours=4.5).total_seconds())


def test_sla_report_counts_met_resolution_and_records_alerts_once(monkeypatch):
    now = datetime(2026, 11, 28, 16, tzinfo=timezone.utc)
    resolved = {
        "ticket_id": "SUP-MET",
        "subject": "Resolved ticket",
        "customer_name": "Casey",
        "status": "Resolved",
        "priority": "Critical",
        "created_at": (now - timedelta(hours=1)).isoformat(),
        "first_response_at": (now - timedelta(minutes=45)).isoformat(),
        "resolved_at": (now - timedelta(minutes=15)).isoformat(),
    }
    sla_collection = SimpleNamespace(find_one=lambda *_: None)
    monkeypatch.setattr(
        agent_workspace,
        "database",
        SimpleNamespace(system_settings=sla_collection),
    )

    report = agent_workspace.build_sla_report([resolved], now)

    assert report["counts"]["met"] == 1
    assert report["tickets"] == []


def test_sla_monitor_persists_alert_history_and_deduplicates_notifications(monkeypatch):
    now = datetime(2026, 11, 28, 16, tzinfo=timezone.utc)
    ticket = sample_records(now)[1]
    ticket["data_source"] = "live"
    admin_user = {"_id": ObjectId(), "role": "admin", "is_active": True}
    database = SimpleNamespace(
        tickets=FakeCollection([ticket]),
        system_settings=SimpleNamespace(find_one=lambda *_: None),
        sla_history=FakeCollection(),
        users=FakeCollection([admin_user]),
        notifications=FakeCollection(),
    )
    monkeypatch.setattr(agent_workspace, "database", database)

    agent_workspace.evaluate_sla_notifications(now)
    agent_workspace.evaluate_sla_notifications(now)

    assert len(database.sla_history.documents) == 1
    assert len(database.notifications.documents) == 1
    assert database.notifications.documents[0]["event_type"] == "sla_breached"


def test_agent_analytics_reports_workload_and_history():
    now = datetime(2026, 11, 28, 16, tzinfo=timezone.utc)

    analytics = agent_workspace.build_agent_analytics(sample_records(now), now)

    assert analytics["total_tickets"] == 3
    assert analytics["active_tickets"] == 2
    assert analytics["resolved_tickets"] == 1
    assert analytics["ticket_history"][0]["ticket_id"] == "SUP-TEST-1"
    assert next(row for row in analytics["agents"] if row["agent"] == "Avery Patel")[
        "resolved_tickets"
    ] == 1


def test_groq_insights_validate_classification_and_return_recommendations(monkeypatch):
    async def fake_request(system_prompt, context, json_mode=False):
        assert json_mode
        assert "Jordan Lee" not in context
        assert "jordan@example.test" not in context
        return (
            '{"category":"Billing and Payments","priority":"High","sentiment":"Negative",'
            '"urgency":"High","tags":["payment","duplicate charge"],'
            '"summary":"The customer reports a duplicate charge.",'
            '"recommendations":["Review the payment record."]}'
        )

    monkeypatch.setattr(agent_ai, "_request_groq", fake_request)
    monkeypatch.setattr(agent_ai, "database", SimpleNamespace())
    ticket = {
        "customer_name": "Jordan Lee",
        "customer_email": "jordan@example.test",
        "subject": "Duplicate charge",
        "description": "There are two charges.",
        "messages": [{"author": "Jordan Lee", "body": "Please review this."}],
    }

    result = asyncio.run(agent_ai.generate_ticket_insights(ticket))

    assert result["category"] == "Billing and Payments"
    assert result["priority"] == "High"
    assert result["recommendations"] == ["Review the payment record."]
    assert result["tags"] == ["payment", "duplicate charge"]


def test_duplicate_detection_returns_real_ticket_ids_and_scores(monkeypatch):
    records = [
        {
            "ticket_id": "SUP-OLD",
            "subject": "Payment charged twice",
            "description": "Customer reports duplicate payment charge.",
            "status": "Open",
        },
        {
            "ticket_id": "SUP-OTHER",
            "subject": "Change account password",
            "description": "Login trouble on mobile.",
            "status": "Resolved",
        },
    ]
    monkeypatch.setattr(
        agent_ai,
        "database",
        SimpleNamespace(tickets=SimpleNamespace(find=lambda *_: records)),
    )

    matches = agent_ai.find_similar_tickets(
        {
            "ticket_id": "SUP-NEW",
            "subject": "Payment charged twice",
            "description": "Duplicate payment charge.",
        }
    )

    assert len(matches) == 1
    assert matches[0]["ticket_id"] == "SUP-OLD"
    assert 0 < matches[0]["similarity"] <= 1


@pytest.mark.parametrize(
    ("status_code", "expected_detail"),
    [
        (401, "rejected the API key"),
        (404, "configured model"),
        (429, "usage quota"),
        (400, "request format"),
        (503, "temporarily unavailable"),
    ],
)
def test_groq_http_errors_provide_actionable_details(
    monkeypatch,
    status_code,
    expected_detail,
):
    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def post(self, url, **kwargs):
            response = httpx.Response(
                status_code,
                request=httpx.Request("POST", url),
            )
            response.raise_for_status()
            return response

    monkeypatch.setattr(agent_ai.httpx, "AsyncClient", lambda **kwargs: FakeClient())

    with pytest.raises(agent_ai.AIServiceUnavailable) as error:
        asyncio.run(agent_ai._request_groq("Test prompt", "Ticket context"))

    assert expected_detail in str(error.value)


def test_approve_ai_draft_sends_reply_into_customer_conversation(monkeypatch):
    draft_id = ObjectId()
    customer_id = ObjectId()
    approvals = FakeCollection(
        [{"_id": draft_id, "status": "pending", "ticket_id": "SUP-TEST-1"}]
    )
    ticket = {
        "ticket_id": "SUP-TEST-1",
        "customer_id": str(customer_id),
        "subject": "Payment question",
        "status": "Open",
        "data_source": "live",
        "first_response_at": None,
    }
    messages = FakeCollection(
        [
            {
                "message_id": "customer-reply",
                "ticket_id": "SUP-TEST-1",
                "author": "Alex Customer",
                "author_role": "customer",
                "body": "I still need help.",
                "created_at": "2026-11-29T10:00:00+00:00",
                "internal": False,
            },
            {
                "message_id": "internal-note",
                "ticket_id": "SUP-TEST-1",
                "author": "Avery Patel",
                "author_role": "agent",
                "body": "Check the payment provider.",
                "created_at": "2026-11-29T10:01:00+00:00",
                "internal": True,
            },
        ]
    )
    notifications = FakeCollection()
    fake_database = SimpleNamespace(
        ai_approvals=approvals,
        tickets=FakeCollection([ticket]),
        users=FakeCollection([{"_id": customer_id, "role": "customer"}]),
        ticket_messages=messages,
        notifications=notifications,
    )
    monkeypatch.setattr(agent_routes, "database", fake_database)
    monkeypatch.setattr(customer_routes, "database", fake_database)

    response = api_request(
        "PATCH",
        f"/api/agents/ai-review/{draft_id}",
        {"action": "approve", "body": "I reviewed the charge and will follow up."},
    )

    assert response.status_code == 200
    assert response.json()["delivery_status"] == "sent"
    assert approvals.documents[0]["status"] == "approved"
    assert approvals.documents[0]["reviewed_body"] == "I reviewed the charge and will follow up."
    assert ticket["first_response_at"]
    assert len(notifications.documents) == 1
    assert notifications.documents[0]["user_id"] == str(customer_id)

    customer_ticket = customer_routes.get_customer_ticket(
        "SUP-TEST-1",
        current_user={"id": str(customer_id)},
    )
    assert [message["body"] for message in customer_ticket["messages"]] == [
        "I still need help.",
        "I reviewed the charge and will follow up.",
    ]
    assert customer_ticket["messages"][1]["author_role"] == "agent"

    retry_response = api_request(
        "PATCH",
        f"/api/agents/ai-review/{draft_id}",
        {"action": "approve", "body": "I reviewed the charge and will follow up."},
    )
    assert retry_response.status_code == 200
    assert len(notifications.documents) == 1
    assert len(messages.documents) == 3


def test_approve_ai_draft_requires_a_customer_account(monkeypatch):
    draft_id = ObjectId()
    approvals = FakeCollection(
        [{"_id": draft_id, "status": "pending", "ticket_id": "SUP-TEST-1"}]
    )
    fake_database = SimpleNamespace(
        ai_approvals=approvals,
        tickets=FakeCollection(
            [{"ticket_id": "SUP-TEST-1", "customer_id": "manual-customer", "data_source": "live"}]
        ),
        users=FakeCollection(),
        ticket_messages=FakeCollection(),
        notifications=FakeCollection(),
    )
    monkeypatch.setattr(agent_routes, "database", fake_database)

    response = api_request(
        "PATCH",
        f"/api/agents/ai-review/{draft_id}",
        {"action": "approve", "body": "The reviewed reply."},
    )

    assert response.status_code == 409
    assert "not linked to a customer account" in response.json()["detail"]
    assert fake_database.ticket_messages.documents == []
