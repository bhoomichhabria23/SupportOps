import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from pymongo.errors import PyMongoError

from app.database import database

OPEN_STATUSES = {"Open", "In Progress"}
PENDING_STATUS = "Waiting for Customer"
RESOLVED_STATUSES = {"Resolved", "Closed"}


class TicketListUnavailable(Exception):
    pass


class TicketDetailUnavailable(Exception):
    pass


class TicketMutationUnavailable(Exception):
    pass


def _parse_created_at(value: Any) -> datetime:
    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return datetime.min.replace(tzinfo=timezone.utc)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _list_record(record: dict[str, Any], source: str) -> dict[str, Any]:
    return {
        "ticket_id": record.get("ticket_id", ""),
        "customer_name": record.get("customer_name", "Customer"),
        "subject": record.get("subject", ""),
        "status": record.get("status", "Open"),
        "priority": record.get("priority", "Medium"),
        "assigned_agent": record.get("assigned_agent") or None,
        "category": record.get("category", "General Enquiries"),
        "channel": record.get("channel", "Web"),
        "sla_status": record.get("sla_status", "Pending"),
        "created_at": record.get("created_at", ""),
        "source": source,
    }


def build_ticket_detail(
    record: dict[str, Any],
    source: str,
    messages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "ticket_id": record.get("ticket_id", ""),
        "customer_name": record.get("customer_name", "Customer"),
        "subject": record.get("subject", ""),
        "description": record.get("description", ""),
        "status": record.get("status", "Open"),
        "priority": record.get("priority", "Medium"),
        "assigned_agent": record.get("assigned_agent") or None,
        "category": record.get("category", "General Enquiries"),
        "channel": record.get("channel", "Web"),
        "sentiment": record.get("sentiment") or "Neutral",
        "created_at": record.get("created_at", ""),
        "updated_at": record.get("updated_at", ""),
        "first_response_at": record.get("first_response_at") or None,
        "sla_deadline": record.get("sla_deadline") or None,
        "sla_status": record.get("sla_status", "Pending"),
        "resolved_at": record.get("resolved_at") or None,
        "resolution_summary": record.get("resolution_summary") or None,
        "customer_satisfaction": record.get("customer_satisfaction") or None,
        "source": source,
        "attachments": [
            {
                "file_id": attachment.get("file_id", ""),
                "filename": attachment.get("filename", ""),
                "content_type": attachment.get("content_type", "application/octet-stream"),
                "size": attachment.get("size", 0),
            }
            for attachment in record.get("attachments", [])
        ],
        "messages": [
            {
                "message_id": message.get("message_id", ""),
                "author": message.get("author", "Support agent"),
                "author_role": message.get("author_role", "agent"),
                "body": message.get("body", ""),
                "internal": message.get("internal", False),
                "created_at": message.get("created_at", ""),
            }
            for message in messages or []
        ],
    }


def build_ticket_list(
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    tickets = [
        _list_record(
            record,
            record.get("source")
            or record.get("data_source")
            or "live",
        )
        for record in records
    ]
    tickets.sort(key=lambda ticket: _parse_created_at(ticket["created_at"]), reverse=True)

    return {
        "tickets": tickets,
        "total_tickets": len(tickets),
        "counts": {
            "open": sum(ticket["status"] in OPEN_STATUSES for ticket in tickets),
            "pending": sum(ticket["status"] == PENDING_STATUS for ticket in tickets),
            "resolved": sum(ticket["status"] in RESOLVED_STATUSES for ticket in tickets),
        },
        "categories": sorted({ticket["category"] for ticket in tickets}),
    }


def load_ticket_list() -> dict[str, Any]:
    try:
        records = list(
            database.tickets.find(
                {"$or": [{"data_source": "live"}, {"source": "manual"}]},
                {
                    "_id": 0,
                    "ticket_id": 1,
                    "customer_name": 1,
                    "subject": 1,
                    "status": 1,
                    "priority": 1,
                    "assigned_agent": 1,
                    "category": 1,
                    "channel": 1,
                    "sla_status": 1,
                    "created_at": 1,
                    "data_source": 1,
                    "source": 1,
                },
            )
        )
    except PyMongoError as exc:
        raise TicketListUnavailable(
            "Tickets are unavailable. Check the SupportOps database connection."
        ) from exc

    return build_ticket_list(records)


def _find_saved_ticket(ticket_id: str, projection: dict[str, int] | None = None) -> dict[str, Any] | None:
    live = database.tickets.find_one(
        {"ticket_id": ticket_id, "data_source": "live"},
        projection,
    )
    if live:
        return live
    return database.tickets.find_one(
        {"ticket_id": ticket_id, "source": "manual"},
        projection,
    )


def _load_ticket_messages(ticket_id: str) -> list[dict[str, Any]]:
    try:
        return list(
            database.ticket_messages.find(
                {"ticket_id": ticket_id},
                {
                    "_id": 0,
                    "message_id": 1,
                    "author": 1,
                    "author_role": 1,
                    "body": 1,
                    "internal": 1,
                    "created_at": 1,
                },
            ).sort("created_at", 1)
        )
    except PyMongoError as exc:
        raise TicketDetailUnavailable(
            "Ticket messages are unavailable. Check the SupportOps database connection."
        ) from exc


def load_ticket_detail(ticket_id: str) -> dict[str, Any] | None:
    try:
        record = _find_saved_ticket(
            ticket_id,
            {
                "_id": 0,
                "ticket_id": 1,
                "customer_name": 1,
                "subject": 1,
                "description": 1,
                "status": 1,
                "priority": 1,
                "assigned_agent": 1,
                "category": 1,
                "channel": 1,
                "sentiment": 1,
                "created_at": 1,
                "updated_at": 1,
                "first_response_at": 1,
                "sla_deadline": 1,
                "sla_status": 1,
                "resolved_at": 1,
                "resolution_summary": 1,
                "customer_satisfaction": 1,
                "attachments": 1,
                "data_source": 1,
                "source": 1,
            },
        )
    except PyMongoError as exc:
        raise TicketDetailUnavailable(
            "Ticket details are unavailable. Check the SupportOps database connection."
        ) from exc

    if record is None:
        return None
    source = record.get("source") or record.get("data_source") or "live"
    return build_ticket_detail(record, source, _load_ticket_messages(ticket_id))


def update_ticket(
    ticket_id: str,
    updates: dict[str, Any],
) -> dict[str, Any] | None:
    try:
        ticket = _find_saved_ticket(
            ticket_id,
            {"created_at": 1, "status": 1, "priority": 1},
        )
        if ticket is None:
            return None
        now = datetime.now(timezone.utc).isoformat()
        changes = {key: value for key, value in updates.items() if key != "ticket_id"}
        changes["updated_at"] = now
        if "status" in changes:
            changes["resolved_at"] = (
                now if changes["status"] in RESOLVED_STATUSES else None
            )
        if "priority" in changes:
            system_settings = getattr(database, "system_settings", None)
            policy = system_settings.find_one({"key": "sla"}) if system_settings is not None else None
            values = policy.get("value", {}) if policy else {}
            default_hours = {"critical": 2, "high": 8, "medium": 24, "low": 72}
            hours = int(
                values.get(
                    changes["priority"].lower(),
                    default_hours.get(changes["priority"].lower(), 24),
                )
            )
            created = _parse_created_at(ticket.get("created_at"))
            if created == datetime.min.replace(tzinfo=timezone.utc):
                created = datetime.now(timezone.utc)
            changes["sla_deadline"] = (created + timedelta(hours=hours)).isoformat()
        result = database.tickets.update_one(
            {"ticket_id": ticket_id, "$or": [{"data_source": "live"}, {"source": "manual"}]},
            {"$set": changes},
        )
        if not result.matched_count:
            return None
        changed_sla_fields = {
            key: {"from": ticket.get(key), "to": changes[key]}
            for key in ("status", "priority")
            if key in changes and ticket.get(key) != changes[key]
        }
        sla_history = getattr(database, "sla_history", None)
        if changed_sla_fields and sla_history is not None:
            sla_history.insert_one(
                {
                    "ticket_id": ticket_id,
                    "event_type": "ticket_sla_changed",
                    "changes": changed_sla_fields,
                    "created_at": now,
                }
            )
        return load_ticket_detail(ticket_id)
    except PyMongoError as exc:
        raise TicketMutationUnavailable(
            "Ticket changes could not be saved. Check the SupportOps database connection."
        ) from exc


def add_ticket_message(
    ticket_id: str,
    author: str,
    body: str,
    internal: bool = False,
) -> dict[str, Any] | None:
    try:
        current_ticket = _find_saved_ticket(
            ticket_id,
            {"_id": 1, "first_response_at": 1},
        )
        if current_ticket is None:
            return None

        now = datetime.now(timezone.utc).isoformat()
        database.ticket_messages.insert_one(
            {
                "message_id": uuid.uuid4().hex,
                "ticket_id": ticket_id,
                "author": author,
                "author_role": "agent",
                "body": body,
                "created_at": now,
                "internal": internal,
            }
        )
        changes = {"updated_at": now}
        if not internal and not current_ticket.get("first_response_at"):
            changes["first_response_at"] = now
        result = database.tickets.update_one(
            {"ticket_id": ticket_id, "$or": [{"data_source": "live"}, {"source": "manual"}]},
            {"$set": changes},
        )
        if not result.matched_count:
            return None
        return load_ticket_detail(ticket_id)
    except PyMongoError as exc:
        raise TicketMutationUnavailable(
            "Reply could not be saved. Check the SupportOps database connection."
        ) from exc

