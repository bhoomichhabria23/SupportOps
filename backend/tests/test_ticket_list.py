from types import SimpleNamespace

from app.services import tickets as ticket_service
from app.services.tickets import build_ticket_detail, build_ticket_list


def stored_tickets():
    return [
        {
            "ticket_id": "SUP-2026-ABCDEF012345",
            "customer_name": "Jordan Lee",
            "customer_email": "jordan@example.test",
            "subject": "Need help with account access",
            "status": "Open",
            "priority": "High",
            "assigned_agent": None,
            "category": "Account and Login",
            "channel": "Web",
            "sla_status": "Pending",
            "created_at": "2026-11-29T12:00:00+00:00",
            "data_source": "live",
        },
        {
            "ticket_id": "SUP-2026-ABCDEF012346",
            "customer_name": "Morgan Lee",
            "subject": "Payment question",
            "status": "Resolved",
            "priority": "Medium",
            "assigned_agent": "Avery Patel",
            "category": "Billing and Payments",
            "channel": "Web",
            "sla_status": "Met",
            "created_at": "2026-11-28T12:00:00+00:00",
            "source": "manual",
        },
    ]


def test_ticket_list_contains_database_tickets_without_customer_emails():
    records = stored_tickets()

    data = build_ticket_list(records)

    assert data["total_tickets"] == 2
    assert [ticket["ticket_id"] for ticket in data["tickets"]] == [
        "SUP-2026-ABCDEF012345",
        "SUP-2026-ABCDEF012346",
    ]
    assert data["counts"] == {"open": 1, "pending": 0, "resolved": 1}
    assert all("customer_email" not in ticket for ticket in data["tickets"])
    assert data["tickets"][0]["source"] == "live"


def test_ticket_list_is_empty_when_database_has_no_tickets(monkeypatch):
    collection = SimpleNamespace(find=lambda query, projection: [])
    monkeypatch.setattr(ticket_service, "database", SimpleNamespace(tickets=collection))

    data = ticket_service.load_ticket_list()

    assert data["total_tickets"] == 0
    assert data["tickets"] == []
    assert data["categories"] == []
    assert data["counts"] == {"open": 0, "pending": 0, "resolved": 0}


def test_ticket_list_loader_uses_mongodb_ticket_records(monkeypatch):
    queries = []

    def find(query, projection):
        queries.append(query)
        return stored_tickets()

    monkeypatch.setattr(
        ticket_service,
        "database",
        SimpleNamespace(tickets=SimpleNamespace(find=find)),
    )

    data = ticket_service.load_ticket_list()

    assert data["total_tickets"] == 2
    assert queries == [{"$or": [{"data_source": "live"}, {"source": "manual"}]}]


def test_ticket_detail_includes_original_message_without_customer_email():
    record = {
        "ticket_id": "SUP-2026-ABCDEF012345",
        "customer_name": "Jordan Lee",
        "customer_email": "jordan@example.test",
        "subject": "Need help with account access",
        "description": "I cannot sign in to my account.",
    }

    detail = build_ticket_detail(record, "live")

    assert detail["ticket_id"] == record["ticket_id"]
    assert detail["description"] == record["description"]
    assert detail["source"] == "live"
    assert "customer_email" not in detail


def test_load_ticket_detail_returns_saved_ticket_without_customer_email(monkeypatch):
    saved_ticket = {
        "ticket_id": "SUP-2026-ABCDEF012345",
        "customer_name": "Jordan Lee",
        "customer_email": "jordan@example.test",
        "subject": "Need help with account access",
        "description": "I cannot sign in to my account.",
        "status": "Open",
        "priority": "High",
        "source": "manual",
    }

    def find_one(query, projection=None):
        if query["ticket_id"] != saved_ticket["ticket_id"]:
            return None
        if "$or" in query and not any(
            all(saved_ticket.get(key) == value for key, value in branch.items())
            for branch in query["$or"]
        ):
            return None
        return saved_ticket

    message_collection = SimpleNamespace(
        find=lambda query, projection: SimpleNamespace(sort=lambda key, direction: [])
    )
    monkeypatch.setattr(
        ticket_service,
        "database",
        SimpleNamespace(
            tickets=SimpleNamespace(find_one=find_one),
            ticket_messages=message_collection,
        ),
    )

    detail = ticket_service.load_ticket_detail(saved_ticket["ticket_id"])

    assert detail["source"] == "manual"
    assert detail["description"] == saved_ticket["description"]
    assert "customer_email" not in detail
