from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import logging
from statistics import fmean
from typing import Any
import uuid

from pymongo.errors import DuplicateKeyError, PyMongoError

from app.database import database

DEFAULT_RESOLUTION_SLA = timedelta(hours=24)
DEFAULT_SLA_POLICY = {"first_response_hours": 4, "critical": 2, "high": 8, "medium": 24, "low": 72}
ACTIVE_STATUSES = {"Open", "In Progress", "Waiting for Customer"}
RESOLVED_STATUSES = {"Resolved", "Closed"}
PRIORITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
logger = logging.getLogger(__name__)


class AgentWorkspaceUnavailable(Exception):
    pass


def parse_timestamp(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


def load_agent_records() -> list[dict[str, Any]]:
    try:
        records = list(
            database.tickets.find(
                {"$or": [{"data_source": "live"}, {"source": "manual"}]},
                {"_id": 0},
            )
        )
    except PyMongoError as exc:
        raise AgentWorkspaceUnavailable(
            "Agent ticket data is unavailable. Check the SupportOps database connection."
        ) from exc

    return records


def build_sla_ticket(
    record: dict[str, Any],
    now: datetime,
    policy: dict[str, int] | None = None,
) -> dict[str, Any]:
    created_at = parse_timestamp(record.get("created_at"))
    if created_at is None:
        raise ValueError(f"{record.get('ticket_id', 'Ticket')} has an invalid creation time.")

    first_response_at = parse_timestamp(record.get("first_response_at"))
    resolved_at = parse_timestamp(record.get("resolved_at"))
    is_resolved = record.get("status") in RESOLVED_STATUSES

    policy = {**DEFAULT_SLA_POLICY, **(policy or {})}
    priority_key = str(record.get("priority", "Medium")).lower()
    resolution_sla = timedelta(
        hours=int(policy.get(priority_key, DEFAULT_SLA_POLICY.get(priority_key, 24)))
    )
    first_response_sla = timedelta(hours=int(policy.get("first_response_hours", 4)))
    response_deadline = created_at + first_response_sla
    response_status = (
        "Pending"
        if first_response_at is None and now < response_deadline
        else "Breached"
        if first_response_at is None or first_response_at > response_deadline
        else "Met"
    )
    resolution_deadline = created_at + resolution_sla
    if is_resolved:
        deadline = resolution_deadline
        state = (
            "Met"
            if resolved_at
            and resolved_at <= deadline
            and response_status == "Met"
            else "Breached"
        )
        stage = "resolution"
        remaining_seconds = 0
    else:
        stage = "resolution" if first_response_at else "first_response"
        target = resolution_sla if first_response_at else first_response_sla
        deadline = resolution_deadline if first_response_at else response_deadline
        seconds_left = (deadline - now).total_seconds()
        remaining_seconds = max(0, int(seconds_left))
        if seconds_left <= 0:
            state = "Breached"
        elif seconds_left <= target.total_seconds() * 0.25:
            state = "At Risk"
        else:
            state = "Within SLA"
        if response_status == "Breached":
            state = "Breached"

    return {
        "ticket_id": record.get("ticket_id", ""),
        "subject": record.get("subject", ""),
        "customer_name": record.get("customer_name", "Customer"),
        "status": record.get("status", "Open"),
        "priority": record.get("priority", "Medium"),
        "category": record.get("category", "General Enquiries"),
        "assigned_agent": record.get("assigned_agent") or None,
        "created_at": created_at.isoformat(),
        "sla_stage": stage,
        "sla_deadline": deadline.isoformat(),
        "sla_status": state,
        "first_response_sla_status": response_status,
        "first_response_target_hours": int(first_response_sla.total_seconds() / 3600),
        "resolution_target_hours": int(resolution_sla.total_seconds() / 3600),
        "remaining_seconds": remaining_seconds,
        "is_escalated": bool(record.get("escalated_at")),
        "source": record.get("source", ""),
    }


def build_agent_overview(
    records: list[dict[str, Any]],
    agent_name: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    active = [record for record in records if record.get("status") in ACTIVE_STATUSES]
    sla_tickets = [build_sla_ticket(record, now) for record in active]
    priority_queue = sorted(
        sla_tickets,
        key=lambda ticket: (
            0 if ticket["sla_status"] == "Breached" else
            1 if ticket["sla_status"] == "At Risk" else 2,
            PRIORITY_ORDER.get(ticket["priority"], len(PRIORITY_ORDER)),
            ticket["sla_deadline"],
        ),
    )
    categories: Counter[str] = Counter()
    monthly_counts: Counter[tuple[int, int]] = Counter()
    activity_feed = []
    customer_activity: dict[str, dict[str, Any]] = {}
    latest_created = now
    for record in records:
        created_at = parse_timestamp(record.get("created_at"))
        if created_at is None:
            raise ValueError(f"{record.get('ticket_id', 'Ticket')} has an invalid creation time.")
        latest_created = max(latest_created, created_at)
        categories[record.get("category") or "General Enquiries"] += 1
        monthly_counts[(created_at.year, created_at.month)] += 1
        customer_id = str(
            record.get("customer_id")
            or record.get("customer_email")
            or record.get("customer_name")
            or record.get("ticket_id")
        )
        customer = customer_activity.setdefault(
            customer_id,
            {
                "customer_id": customer_id,
                "customer_name": record.get("customer_name", "Customer"),
                "ticket_count": 0,
                "last_ticket_at": created_at,
            },
        )
        customer["ticket_count"] += 1
        customer["last_ticket_at"] = max(customer["last_ticket_at"], created_at)
        events = [
            (
                created_at,
                "created",
                record.get("customer_name", "Customer"),
                "created a ticket",
            )
        ]
        first_response_at = parse_timestamp(record.get("first_response_at"))
        if first_response_at:
            events.append(
                (
                    first_response_at,
                    "reply",
                    record.get("assigned_agent") or "Support team",
                    "added the first response",
                )
            )
        resolved_at = parse_timestamp(record.get("resolved_at"))
        if resolved_at:
            events.append(
                (
                    resolved_at,
                    "resolved",
                    record.get("assigned_agent") or "Support team",
                    "resolved the ticket",
                )
            )
        for event_at, event_type, actor, action in events:
            activity_feed.append(
                {
                    "id": f"{record.get('ticket_id')}:{event_type}",
                    "event_type": event_type,
                    "actor": actor,
                    "action": action,
                    "ticket_id": record.get("ticket_id", ""),
                    "subject": record.get("subject", ""),
                    "timestamp": event_at.isoformat(),
                }
            )

    month_index = latest_created.year * 12 + latest_created.month - 1
    volume_by_month = []
    for offset in range(-5, 1):
        year, index = divmod(month_index + offset, 12)
        month = index + 1
        volume_by_month.append(
            {
                "month": datetime(year, month, 1).strftime("%b"),
                "year": year,
                "count": monthly_counts[(year, month)],
            }
        )
    activity_feed.sort(key=lambda activity: activity["timestamp"], reverse=True)
    recent_customers = sorted(
        customer_activity.values(),
        key=lambda customer: customer["last_ticket_at"],
        reverse=True,
    )[:6]
    for customer in recent_customers:
        customer["last_ticket_at"] = customer["last_ticket_at"].isoformat()

    return {
        "total_tickets": len(records),
        "metrics": {
            "assigned_tickets": sum(
                record.get("assigned_agent") == agent_name for record in active
            ),
            "urgent_cases": sum(
                record.get("priority") in {"Critical", "High"} for record in active
            ),
            "pending_responses": sum(
                not record.get("first_response_at") for record in active
            ),
            "sla_alerts": sum(
                ticket["sla_status"] in {"At Risk", "Breached"}
                for ticket in sla_tickets
            ),
        },
        "priority_queue": priority_queue[:12],
        "tickets_by_category": [
            {"name": name, "count": count}
            for name, count in sorted(categories.items(), key=lambda item: (-item[1], item[0]))
        ],
        "volume_by_month": volume_by_month,
        "activity_feed": activity_feed[:10],
        "recent_customers": recent_customers,
    }


def build_sla_report(
    records: list[dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    policy = DEFAULT_SLA_POLICY.copy()
    try:
        system_settings = getattr(database, "system_settings", None)
        saved = system_settings.find_one({"key": "sla"}) if system_settings is not None else None
        if saved:
            policy.update(saved.get("value", {}))
    except PyMongoError as exc:
        raise AgentWorkspaceUnavailable(
            "SLA policy is unavailable. Check the SupportOps database connection."
        ) from exc
    tracked = [
        build_sla_ticket(record, now, policy)
        for record in records
        if record.get("status") in ACTIVE_STATUSES | RESOLVED_STATUSES
    ]
    tickets = [
        ticket
        for ticket in tracked
        if ticket["status"] in ACTIVE_STATUSES
    ]
    state_order = {"Breached": 0, "At Risk": 1, "Within SLA": 2}
    tickets.sort(
        key=lambda ticket: (
            state_order.get(ticket["sla_status"], 3),
            PRIORITY_ORDER.get(ticket["priority"], len(PRIORITY_ORDER)),
            ticket["sla_deadline"],
        )
    )
    return {
        "targets": {
            "first_response_hours": int(policy["first_response_hours"]),
            "resolution_hours": int(policy.get("medium", DEFAULT_RESOLUTION_SLA.total_seconds() / 3600)),
            "resolution_by_priority": {
                priority.title(): int(policy[priority])
                for priority in ("critical", "high", "medium", "low")
            },
        },
        "counts": {
            "breached": sum(ticket["sla_status"] == "Breached" for ticket in tracked),
            "at_risk": sum(ticket["sla_status"] == "At Risk" for ticket in tickets),
            "within_sla": sum(ticket["sla_status"] == "Within SLA" for ticket in tickets),
            "met": sum(ticket["sla_status"] == "Met" for ticket in tracked),
            "escalated": sum(ticket["is_escalated"] for ticket in tickets),
        },
        "tickets": tickets,
    }


def evaluate_sla_notifications(now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    records = load_agent_records()
    report = build_sla_report(records, now)
    policy = {
        "first_response_hours": report["targets"]["first_response_hours"],
        **{
            priority.lower(): hours
            for priority, hours in report["targets"]["resolution_by_priority"].items()
        },
    }
    tracked = [
        build_sla_ticket(record, now, policy)
        for record in records
        if record.get("status") in ACTIVE_STATUSES | RESOLVED_STATUSES
    ]
    for ticket in tracked:
        if ticket["sla_status"] not in {"At Risk", "Breached", "Met"}:
            continue
        event_key = ":".join(
            (
                ticket["ticket_id"],
                ticket["sla_stage"],
                ticket["sla_status"],
                ticket["sla_deadline"],
            )
        )
        history = database.sla_history
        if history.find_one({"event_key": event_key}, {"_id": 1}) is None:
            history.insert_one(
                {
                    "event_key": event_key,
                    "ticket_id": ticket["ticket_id"],
                    "event_type": f"sla_{ticket['sla_status'].lower().replace(' ', '_')}",
                    "stage": ticket["sla_stage"],
                    "status": ticket["sla_status"],
                    "deadline": ticket["sla_deadline"],
                    "created_at": now.isoformat(),
                }
            )

        if ticket["assigned_agent"]:
            agent = database.users.find_one(
                {
                    "role": "agent",
                    "full_name": ticket["assigned_agent"],
                    "is_active": {"$ne": False},
                },
                {"_id": 1},
            )
            recipients = [agent] if agent else []
        else:
            recipients = []
        if not recipients:
            recipients = list(
                database.users.find(
                    {"role": "admin", "is_active": {"$ne": False}},
                    {"_id": 1},
                )
            )
        for recipient in recipients:
            notification_key = f"{event_key}:{recipient['_id']}"
            if database.notifications.find_one(
                {"sla_event_key": notification_key},
                {"_id": 1},
            ):
                continue
            try:
                database.notifications.insert_one(
                    {
                        "sla_event_key": notification_key,
                        "user_id": str(recipient["_id"]),
                        "ticket_id": ticket["ticket_id"],
                        "event_type": f"sla_{ticket['sla_status'].lower().replace(' ', '_')}",
                        "title": f"Ticket {ticket['sla_status'].lower()}",
                        "message": (
                            f"{ticket['sla_stage'].replace('_', ' ').title()} SLA for "
                            f"{ticket['ticket_id']} is {ticket['sla_status'].lower()}."
                        ),
                        "is_read": False,
                        "created_at": now.isoformat(),
                    }
                )
            except DuplicateKeyError:
                continue


def build_agent_analytics(
    records: list[dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    workload: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "agent": "",
            "assigned_tickets": 0,
            "active_tickets": 0,
            "resolved_tickets": 0,
            "first_response_minutes": [],
            "resolution_hours": [],
        }
    )
    response_durations = []
    resolution_durations = []
    monthly_counts: Counter[tuple[int, int]] = Counter()
    history = []

    for record in records:
        created_at = parse_timestamp(record.get("created_at"))
        if created_at is None:
            raise ValueError(f"{record.get('ticket_id', 'Ticket')} has an invalid creation time.")
        month_key = (created_at.year, created_at.month)
        monthly_counts[month_key] += 1

        agent = record.get("assigned_agent") or "Unassigned"
        stats = workload[agent]
        stats["agent"] = agent
        stats["assigned_tickets"] += 1
        if record.get("status") in ACTIVE_STATUSES:
            stats["active_tickets"] += 1
        if record.get("status") in RESOLVED_STATUSES:
            stats["resolved_tickets"] += 1

        first_response_at = parse_timestamp(record.get("first_response_at"))
        if first_response_at:
            minutes = max(0, (first_response_at - created_at).total_seconds() / 60)
            stats["first_response_minutes"].append(minutes)
            response_durations.append(minutes)

        resolved_at = parse_timestamp(record.get("resolved_at"))
        if resolved_at:
            hours = max(0, (resolved_at - created_at).total_seconds() / 3600)
            stats["resolution_hours"].append(hours)
            resolution_durations.append(hours)

        history.append(
            {
                "ticket_id": record.get("ticket_id", ""),
                "subject": record.get("subject", ""),
                "status": record.get("status", "Open"),
                "priority": record.get("priority", "Medium"),
                "assigned_agent": record.get("assigned_agent") or None,
                "created_at": created_at.isoformat(),
                "resolved_at": resolved_at.isoformat() if resolved_at else None,
            }
        )

    agent_rows = []
    for stats in workload.values():
        agent_rows.append(
            {
                "agent": stats["agent"],
                "assigned_tickets": stats["assigned_tickets"],
                "active_tickets": stats["active_tickets"],
                "resolved_tickets": stats["resolved_tickets"],
                "average_first_response_minutes": (
                    round(fmean(stats["first_response_minutes"]), 1)
                    if stats["first_response_minutes"]
                    else None
                ),
                "average_resolution_hours": (
                    round(fmean(stats["resolution_hours"]), 1)
                    if stats["resolution_hours"]
                    else None
                ),
            }
        )

    months = []
    month_index = now.year * 12 + now.month - 1
    for offset in range(-5, 1):
        year, index = divmod(month_index + offset, 12)
        month = index + 1
        months.append(
            {
                "month": datetime(year, month, 1).strftime("%b"),
                "year": year,
                "count": monthly_counts[(year, month)],
            }
        )

    history.sort(key=lambda ticket: ticket["created_at"], reverse=True)
    agent_rows.sort(key=lambda row: (-row["active_tickets"], row["agent"]))
    return {
        "total_tickets": len(records),
        "active_tickets": sum(record.get("status") in ACTIVE_STATUSES for record in records),
        "resolved_tickets": sum(record.get("status") in RESOLVED_STATUSES for record in records),
        "average_first_response_minutes": (
            round(fmean(response_durations), 1) if response_durations else None
        ),
        "average_resolution_hours": (
            round(fmean(resolution_durations), 1) if resolution_durations else None
        ),
        "status_breakdown": [
            {"name": name, "count": count}
            for name, count in sorted(Counter(record.get("status", "Open") for record in records).items())
        ],
        "monthly_volume": months,
        "agents": agent_rows,
        "ticket_history": history[:12],
    }


def escalate_ticket(ticket_id: str, agent_name: str) -> dict[str, Any] | None:
    try:
        records = load_agent_records()
        record = next((item for item in records if item.get("ticket_id") == ticket_id), None)
        if record is None:
            return None
        now = datetime.now(timezone.utc).isoformat()
        escalation_id = uuid.uuid4().hex
        changes = {
            "escalated_at": now,
            "escalated_by": agent_name,
            "escalation_event_id": escalation_id,
        }
        result = database.tickets.update_one(
            {"ticket_id": ticket_id, "$or": [{"data_source": "live"}, {"source": "manual"}]},
            {"$set": changes},
        )
        if not result.matched_count:
            return None
        database.sla_history.insert_one(
            {
                "event_key": f"escalation:{escalation_id}",
                "ticket_id": ticket_id,
                "event_type": "ticket_escalated",
                "status": "Escalated",
                "created_at": now,
                "actor": agent_name,
            }
        )
        admins = database.users.find(
            {"role": "admin", "is_active": {"$ne": False}},
            {"_id": 1},
        )
        for admin_user in admins:
            notification_key = f"escalation:{escalation_id}:{admin_user['_id']}"
            database.notifications.insert_one(
                {
                    "sla_event_key": notification_key,
                    "user_id": str(admin_user["_id"]),
                    "ticket_id": ticket_id,
                    "event_type": "ticket_escalated",
                    "title": f"Ticket escalated: {ticket_id}",
                    "message": f"{agent_name} escalated this ticket for additional support.",
                    "is_read": False,
                    "created_at": now,
                }
            )
        return {"ticket_id": ticket_id, **changes}
    except (AgentWorkspaceUnavailable, PyMongoError) as exc:
        raise AgentWorkspaceUnavailable(
            "Ticket escalation could not be saved. Check the SupportOps database connection."
        ) from exc
