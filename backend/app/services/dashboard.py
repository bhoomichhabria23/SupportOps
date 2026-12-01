import statistics
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from pymongo.errors import PyMongoError

from app.database import database

ACTIVE_STATUSES = {"Open", "In Progress", "Waiting for Customer"}
PRIORITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}


class DashboardDataUnavailable(Exception):
    pass


def _parse_timestamp(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        timestamp = value
    else:
        try:
            timestamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=timezone.utc)
    return timestamp


def _month_key(timestamp: datetime, offset: int) -> tuple[int, int]:
    month_index = timestamp.year * 12 + timestamp.month - 1 + offset
    year, month_index = divmod(month_index, 12)
    return year, month_index + 1


def build_dashboard_data(
    records: list[dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    active_tickets = [
        record for record in records if record.get("status") in ACTIVE_STATUSES
    ]
    response_durations = []
    satisfaction_scores = []
    category_counts = Counter()
    month_counts = Counter()
    customer_activity: dict[str, dict[str, Any]] = {}
    activity_feed = []
    sla_values = []

    for record in records:
        ticket_id = str(record.get("ticket_id") or "")
        created_at = _parse_timestamp(record.get("created_at"))
        if created_at is None:
            raise ValueError(f"{ticket_id or 'Ticket'} has an invalid creation time.")

        category = record.get("category") or "General Enquiries"
        category_counts[category] += 1
        month_counts[(created_at.year, created_at.month)] += 1

        response_at = _parse_timestamp(record.get("first_response_at"))
        if response_at is not None:
            response_durations.append(
                max(0.0, (response_at - created_at).total_seconds() / 60)
            )

        satisfaction = record.get("customer_satisfaction")
        if satisfaction not in (None, ""):
            satisfaction_scores.append(float(satisfaction))

        customer_name = record.get("customer_name") or "Customer"
        customer_id = (
            record.get("customer_id")
            or record.get("customer_email")
            or record.get("customer_name")
        )
        if customer_id:
            customer = customer_activity.setdefault(
                str(customer_id),
                {
                    "customer_id": str(customer_id),
                    "customer_name": customer_name,
                    "ticket_count": 0,
                    "last_ticket_at": created_at.isoformat(),
                    "_last_ticket_datetime": created_at,
                },
            )
            customer["ticket_count"] += 1
            if created_at > customer["_last_ticket_datetime"]:
                customer["last_ticket_at"] = created_at.isoformat()
                customer["_last_ticket_datetime"] = created_at

        events = [
            (
                created_at,
                "created",
                customer_name,
                "created a new ticket",
            )
        ]
        if response_at is not None:
            events.append(
                (
                    response_at,
                    "reply",
                    record.get("assigned_agent") or "Support team",
                    "sent a first reply",
                )
            )

        sla_status = record.get("sla_status")
        if sla_status:
            sla_values.append(sla_status)

        resolved_at = _parse_timestamp(record.get("resolved_at"))
        if resolved_at is not None:
            events.append(
                (
                    resolved_at,
                    "resolved",
                    record.get("assigned_agent") or "Support team",
                    "resolved a ticket",
                )
            )

        for event_at, event_type, actor, action in events:
            activity_feed.append(
                {
                    "id": f"{ticket_id}:{event_type}",
                    "event_type": event_type,
                    "actor": actor,
                    "action": action,
                    "ticket_id": ticket_id,
                    "subject": record.get("subject", ""),
                    "timestamp": event_at.isoformat(),
                }
            )

    priority_queue = sorted(
        active_tickets,
        key=lambda record: (
            PRIORITY_ORDER.get(record.get("priority"), len(PRIORITY_ORDER)),
            _parse_timestamp(record.get("sla_deadline")) or datetime.max.replace(
                tzinfo=timezone.utc
            ),
            _parse_timestamp(record.get("created_at")) or datetime.max.replace(
                tzinfo=timezone.utc
            ),
        ),
    )
    assigned_agent_count = sum(
        not record.get("assigned_agent") for record in active_tickets
    )
    active_chat_count = sum(
        record.get("channel") == "Chat" for record in active_tickets
    )

    volume_by_month = []
    for offset in range(-5, 1):
        year, month = _month_key(now, offset)
        volume_by_month.append(
            {
                "month": datetime(year, month, 1).strftime("%b"),
                "year": year,
                "count": month_counts[(year, month)],
            }
        )

    recent_customers = sorted(
        customer_activity.values(),
        key=lambda customer: customer["_last_ticket_datetime"],
        reverse=True,
    )[:6]
    for customer in recent_customers:
        customer.pop("_last_ticket_datetime")

    activity_feed.sort(key=lambda event: event["timestamp"], reverse=True)

    return {
        "data_source": "mongodb",
        "total_tickets": len(records),
        "metrics": {
            "open_tickets": len(active_tickets),
            "average_first_response_minutes": (
                round(statistics.fmean(response_durations), 1)
                if response_durations
                else None
            ),
            "csat_average": (
                round(statistics.fmean(satisfaction_scores), 2)
                if satisfaction_scores
                else None
            ),
            "sla_compliance_percent": (
                round(
                    sum(value in {"Met", "Within SLA"} for value in sla_values)
                    * 100
                    / len(sla_values),
                    1,
                )
                if sla_values
                else None
            ),
            "unassigned_tickets": assigned_agent_count,
            "active_chats": active_chat_count,
        },
        "tickets_by_category": [
            {"name": name, "count": count}
            for name, count in sorted(
                category_counts.items(), key=lambda item: (-item[1], item[0])
            )
        ],
        "volume_by_month": volume_by_month,
        "priority_queue": [
            {
                "ticket_id": record.get("ticket_id", ""),
                "customer_name": record.get("customer_name") or "Customer",
                "subject": record.get("subject", ""),
                "category": record.get("category") or "General Enquiries",
                "priority": record.get("priority") or "Medium",
                "status": record.get("status") or "Open",
                "assigned_agent": record.get("assigned_agent") or None,
                "sla_status": record.get("sla_status") or "Pending",
                "created_at": record.get("created_at", ""),
            }
            for record in priority_queue[:8]
        ],
        "activity_feed": activity_feed[:10],
        "recent_customers": recent_customers,
    }


def load_dashboard_data() -> dict[str, Any]:
    try:
        records = list(
            database.tickets.find(
                {"$or": [{"data_source": "live"}, {"source": "manual"}]},
                {"_id": 0},
            )
        )
    except PyMongoError as exc:
        raise DashboardDataUnavailable(
            "Live ticket data is unavailable. Check the SupportOps database connection."
        ) from exc
    return build_dashboard_data(records)
