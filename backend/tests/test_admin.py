from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.routes import admin, auth


class FakeUsers:
    def __init__(self, users):
        self.users = users

    def find(self, query, projection):
        allowed_roles = query["role"]["$in"]
        return [
            dict(user)
            for user in self.users
            if user["role"] in allowed_roles
        ]


class FakeAuditCursor(list):
    def sort(self, key, direction):
        super().sort(key=lambda row: row.get(key, ""), reverse=direction < 0)
        return self

    def limit(self, count):
        return FakeAuditCursor(self[:count])


class FakeAuditLogs:
    def __init__(self, logs):
        self.logs = logs

    def find(self, query, projection):
        assert all(
            field in projection
            for field in ("actor_name", "action", "target", "metadata", "created_at")
        )
        return FakeAuditCursor(self.logs)


class FakeAssignmentCollection:
    def __init__(self, documents=None):
        self.documents = documents or []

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

    def find_one(self, query, projection=None):
        return next(
            (document for document in self.documents if self.matches(document, query)),
            None,
        )

    def update_one(self, query, update):
        document = self.find_one(query)
        if document is None:
            return SimpleNamespace(matched_count=0)
        document.update(update.get("$set", {}))
        return SimpleNamespace(matched_count=1)

    def insert_one(self, document):
        self.documents.append(dict(document))
        return SimpleNamespace(inserted_id="inserted")


class FakeSettingsCollection:
    def __init__(self):
        self.document = None

    def find_one(self, query):
        return self.document if self.document and self.document.get("key") == query["key"] else None

    def update_one(self, query, update, upsert=False):
        self.document = dict(update["$set"])
        return SimpleNamespace(matched_count=1, upserted_id="inserted" if upsert else None)


def test_team_list_includes_customer_accounts(monkeypatch):
    users = [
        {
            "_id": "agent-id",
            "full_name": "Avery Agent",
            "email": "avery@example.test",
            "role": "agent",
        },
        {"_id": "admin-id", "full_name": "Riley Admin", "email": "riley@example.test", "role": "admin"},
        {"_id": "customer-id", "full_name": "Casey Customer", "email": "casey@example.test", "role": "customer"},
    ]
    monkeypatch.setattr(admin, "database", SimpleNamespace(users=FakeUsers(users)))

    response = admin.list_team(current_user={"id": "admin-id"})

    assert {member["role"] for member in response["members"]} == {
        "agent",
        "admin",
        "customer",
    }


def test_audit_list_includes_event_details(monkeypatch):
    logs = [
        {
            "_id": "log-id",
            "actor_name": "Riley Admin",
            "action": "team_status_changed",
            "target": "Avery Agent",
            "metadata": {"is_active": False},
            "created_at": "2026-11-29T10:00:00+00:00",
        }
    ]
    monkeypatch.setattr(admin, "database", SimpleNamespace(audit_logs=FakeAuditLogs(logs)))

    response = admin.list_audit_logs(current_user={"id": "admin-id"})

    assert response["logs"][0]["action"] == "team_status_changed"
    assert response["logs"][0]["metadata"] == {"is_active": False}
    assert response["logs"][0]["created_at"] == "2026-11-29T10:00:00+00:00"


def test_admin_analytics_returns_empty_counts_without_tickets(monkeypatch):
    queries = []

    def find(query):
        queries.append(query)
        return []

    monkeypatch.setattr(
        admin,
        "database",
        SimpleNamespace(tickets=SimpleNamespace(find=find)),
    )

    result = admin.get_admin_analytics(current_user={"id": "admin-id"})

    assert queries == [admin.LIVE_TICKETS_QUERY]
    assert result == {
        "total_tickets": 0,
        "open_tickets": 0,
        "resolved_tickets": 0,
        "average_resolution_hours": None,
        "average_first_response_minutes": None,
        "source_counts": {"live": 0, "manual": 0},
        "agents": [],
        "categories": [],
        "priorities": [],
        "statuses": [],
        "sentiments": [],
    }


def test_admin_analytics_applies_date_category_agent_and_source_filters(monkeypatch):
    records = [
        {
            "ticket_id": "SUP-IN-RANGE",
            "category": "Billing",
            "priority": "High",
            "status": "Open",
            "sentiment": "Negative",
            "assigned_agent": "Avery Agent",
            "source": "manual",
            "created_at": "2026-11-29T10:00:00+00:00",
        },
        {
            "ticket_id": "SUP-OUT-OF-RANGE",
            "category": "Login",
            "priority": "Low",
            "status": "Resolved",
            "sentiment": "Neutral",
            "assigned_agent": "Other Agent",
            "source": "live",
            "created_at": "2026-10-29T10:00:00+00:00",
        },
    ]
    monkeypatch.setattr(
        admin,
        "database",
        SimpleNamespace(tickets=SimpleNamespace(find=lambda *_: records)),
    )

    result = admin.get_admin_analytics(
        date_from=date(2026, 11, 1),
        date_to=date(2026, 11, 30),
        category="Billing",
        agent="Avery Agent",
        source="manual",
        current_user={"id": "admin-id"},
    )

    assert result["total_tickets"] == 1
    assert result["categories"] == [{"name": "Billing", "count": 1}]
    assert result["agents"] == [{"name": "Avery Agent", "count": 1}]
    assert result["source_counts"] == {"live": 0, "manual": 1}


def test_category_settings_are_saved_and_used_by_ticket_workflows(monkeypatch):
    settings_collection = FakeSettingsCollection()
    monkeypatch.setattr(
        admin,
        "database",
        SimpleNamespace(system_settings=settings_collection, audit_logs=FakeAssignmentCollection()),
    )
    categories = [
        admin.CategorySetting(name=name, is_active=name != "Billing and Payments")
        for name in admin.CATEGORIES
    ]

    response = admin.update_category_settings(
        admin.CategorySettingsRequest(categories=categories),
        current_user={"id": "admin-id", "full_name": "Riley Admin"},
    )

    from app.services.ticket_options import get_active_categories

    assert response["categories"][1]["is_active"] is False
    assert "Billing and Payments" not in get_active_categories(admin.database)


def test_category_settings_reject_disabling_every_category(monkeypatch):
    monkeypatch.setattr(
        admin,
        "database",
        SimpleNamespace(system_settings=FakeSettingsCollection(), audit_logs=FakeAssignmentCollection()),
    )
    categories = [
        admin.CategorySetting(name=name, is_active=False)
        for name in admin.CATEGORIES
    ]

    with pytest.raises(HTTPException, match="At least one ticket category"):
        admin.update_category_settings(
            admin.CategorySettingsRequest(categories=categories),
            current_user={"id": "admin-id", "full_name": "Riley Admin"},
        )


def test_admin_assignment_updates_ticket_and_notifies_customer(monkeypatch):
    ticket = {
        "ticket_id": "SUP-2026-ABC123",
        "customer_id": "customer-id",
        "subject": "Login issue",
        "assigned_agent": None,
        "data_source": "live",
    }
    users = [
        {"_id": "agent-id", "role": "agent", "full_name": "Avery Agent", "is_active": True},
    ]
    tickets = FakeAssignmentCollection([ticket])
    notifications = FakeAssignmentCollection()
    audit_logs = FakeAssignmentCollection()
    monkeypatch.setattr(
        admin,
        "database",
        SimpleNamespace(
            tickets=tickets,
            users=FakeAssignmentCollection(users),
            notifications=notifications,
            audit_logs=audit_logs,
        ),
    )

    response = admin.assign_ticket(
        ticket["ticket_id"],
        admin.TicketAssignmentRequest(assigned_agent="Avery Agent"),
        current_user={"id": "admin-id", "full_name": "Riley Admin"},
    )

    assert response["assigned_agent"] == "Avery Agent"
    assert ticket["assigned_agent"] == "Avery Agent"
    assert len(notifications.documents) == 2
    notification = next(
        item for item in notifications.documents if item["event_type"] == "agent_assigned"
    )
    assert notification["user_id"] == "customer-id"
    assert notification["event_type"] == "agent_assigned"
    assert "Avery Agent" in notification["message"]
    assert notification["ticket_id"] == ticket["ticket_id"]
    agent_notification = next(
        item for item in notifications.documents if item["event_type"] == "ticket_assigned"
    )
    assert agent_notification["user_id"] == "agent-id"

    admin.assign_ticket(
        ticket["ticket_id"],
        admin.TicketAssignmentRequest(assigned_agent="Avery Agent"),
        current_user={"id": "admin-id", "full_name": "Riley Admin"},
    )
    assert len(notifications.documents) == 2


def test_admin_cannot_assign_ticket_to_inactive_agent(monkeypatch):
    ticket = {
        "ticket_id": "SUP-2026-ABC123",
        "customer_id": "customer-id",
        "subject": "Login issue",
        "assigned_agent": None,
        "data_source": "live",
    }
    monkeypatch.setattr(
        admin,
        "database",
        SimpleNamespace(
            tickets=FakeAssignmentCollection([ticket]),
            users=FakeAssignmentCollection([
                {"role": "agent", "full_name": "Avery Agent", "is_active": False},
            ]),
            notifications=FakeAssignmentCollection(),
            audit_logs=FakeAssignmentCollection(),
        ),
    )

    with pytest.raises(HTTPException) as error:
        admin.assign_ticket(
            ticket["ticket_id"],
            admin.TicketAssignmentRequest(assigned_agent="Avery Agent"),
            current_user={"id": "admin-id", "full_name": "Riley Admin"},
        )

    assert error.value.status_code == 422
    assert ticket["assigned_agent"] is None


def test_admin_creates_agent_with_temporary_password_and_forced_rotation(monkeypatch):
    users = FakeAssignmentCollection()
    audit_logs = FakeAssignmentCollection()
    monkeypatch.setattr(
        admin,
        "database",
        SimpleNamespace(users=users, audit_logs=audit_logs),
    )

    result = admin.create_agent(
        admin.CreateAgentRequest(full_name="Avery Agent", email=" Avery@Example.test "),
        current_user={"id": "admin-id", "full_name": "Riley Admin"},
    )

    assert result["agent"]["email"] == "avery@example.test"
    assert result["temporary_password"]
    assert result["must_change_password"] is True
    assert users.documents[0]["role"] == "agent"
    assert users.documents[0]["is_active"] is True
    assert users.documents[0]["must_change_password"] is True
    assert auth._verify_password(result["temporary_password"], users.documents[0]["password_hash"])
    assert audit_logs.documents[0]["action"] == "agent_created"
