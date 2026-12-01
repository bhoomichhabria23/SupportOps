import uuid
from datetime import date, datetime, timezone
import secrets
from statistics import fmean
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.database import database
from app.config import settings as app_settings
from app.routes.auth import EMAIL_PATTERN, _hash_password, require_admin
from app.services.ticket_options import CATEGORIES

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])
LIVE_TICKETS_QUERY = {"$or": [{"data_source": "live"}, {"source": "manual"}]}


class TeamStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool


class CreateAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=3, max_length=254)


class SLASettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    first_response_hours: int = Field(default=4, gt=0, le=720)
    critical: int = Field(gt=0, le=720)
    high: int = Field(gt=0, le=720)
    medium: int = Field(gt=0, le=720)
    low: int = Field(gt=0, le=720)


class CategorySetting(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    is_active: bool


class CategorySettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    categories: list[CategorySetting] = Field(min_length=1, max_length=20)


class TicketAssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assigned_agent: str | None


def _audit(actor: dict, action: str, target: str, metadata: dict[str, Any] | None = None) -> None:
    database.audit_logs.insert_one(
        {
            "actor_id": actor["id"],
            "actor_name": actor["full_name"],
            "action": action,
            "target": target,
            "metadata": metadata or {},
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except ValueError:
        return None


@router.get("/dashboard")
def get_admin_dashboard(current_user: dict = Depends(require_admin)) -> dict[str, Any]:
    try:
        records = list(database.tickets.find(LIVE_TICKETS_QUERY))
        active_statuses = {"Open", "In Progress", "Waiting for Customer"}
        resolved_statuses = {"Resolved", "Closed"}
        resolved = [record for record in records if record.get("status") in resolved_statuses]
        resolution_hours = []
        for record in resolved:
            created = _parse_time(record.get("created_at"))
            resolved_at = _parse_time(record.get("resolved_at"))
            if created and resolved_at:
                resolution_hours.append(max(0, (resolved_at - created).total_seconds() / 3600))
        satisfaction = [
            float(record["customer_satisfaction"])
            for record in records
            if record.get("customer_satisfaction") not in (None, "")
        ]
        sla_values = [
            record.get("sla_status")
            for record in records
            if record.get("status") in active_statuses or record.get("status") in resolved_statuses
        ]
        compliant = sum(value in {"Met", "Within SLA"} for value in sla_values)
        agents = list(database.users.find({"role": "agent"}, {"_id": 1, "full_name": 1, "is_active": 1}))
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Admin dashboard data could not be loaded.") from exc

    return {
        "total_tickets": len(records),
        "open_tickets": sum(record.get("status") in active_statuses for record in records),
        "resolved_tickets": len(resolved),
        "critical_tickets": sum(record.get("priority") == "Critical" for record in records),
        "sla_compliance": round(compliant * 100 / len(sla_values), 1) if sla_values else None,
        "average_resolution_hours": round(fmean(resolution_hours), 1) if resolution_hours else None,
        "customer_satisfaction": round(fmean(satisfaction), 2) if satisfaction else None,
        "agent_workload": [
            {
                "agent": agent["full_name"],
                "active": sum(
                    record.get("assigned_agent") == agent["full_name"] and record.get("status") in active_statuses
                    for record in records
                ),
            }
            for agent in agents
        ],
    }


@router.get("/team")
def list_team(current_user: dict = Depends(require_admin)) -> dict[str, Any]:
    try:
        users = list(
            database.users.find(
                {"role": {"$in": ["agent", "admin", "customer"]}},
                {
                    "_id": 1,
                    "full_name": 1,
                    "email": 1,
                    "role": 1,
                    "is_active": 1,
                },
            )
        )
        for user in users:
            user["_id"] = str(user["_id"])
            user["is_active"] = user.get("is_active", True)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Team members could not be loaded.") from exc
    return {"members": users}


@router.post("/agents", status_code=201)
def create_agent(
    request: CreateAgentRequest,
    current_user: dict = Depends(require_admin),
) -> dict[str, Any]:
    full_name = request.full_name.strip()
    email = request.email.strip().lower()
    if len(full_name) < 2:
        raise HTTPException(status_code=422, detail="Enter the agent's name.")
    if not EMAIL_PATTERN.fullmatch(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    temporary_password = secrets.token_urlsafe(18)
    user = {
        "full_name": full_name,
        "email": email,
        "password_hash": _hash_password(temporary_password),
        "role": "agent",
        "is_active": True,
        "must_change_password": True,
        "created_at": datetime.now(timezone.utc),
    }
    try:
        if database.users.find_one({"email": email}, {"_id": 1}):
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        result = database.users.insert_one(user)
        _audit(current_user, "agent_created", email, {"full_name": full_name})
    except HTTPException:
        raise
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from exc
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Agent account could not be created.") from exc
    return {
        "agent": {
            "id": str(result.inserted_id),
            "full_name": full_name,
            "email": email,
        },
        "temporary_password": temporary_password,
        "must_change_password": True,
    }


@router.get("/agents")
def list_assignable_agents(current_user: dict = Depends(require_admin)) -> dict[str, Any]:
    try:
        agents = list(
            database.users.find(
                {"role": "agent", "is_active": {"$ne": False}},
                {"_id": 0, "full_name": 1},
            )
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Support agents could not be loaded.") from exc
    return {"agents": sorted({agent["full_name"] for agent in agents if agent.get("full_name")})}


@router.get("/tickets")
def list_assignable_tickets(current_user: dict = Depends(require_admin)) -> dict[str, Any]:
    try:
        tickets = list(
            database.tickets.find(
                LIVE_TICKETS_QUERY,
                {
                    "_id": 0,
                    "ticket_id": 1,
                    "subject": 1,
                    "customer_name": 1,
                    "category": 1,
                    "status": 1,
                    "priority": 1,
                    "assigned_agent": 1,
                    "created_at": 1,
                },
            ).sort("created_at", -1)
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Customer tickets could not be loaded.") from exc
    return {"tickets": tickets}


@router.patch("/tickets/{ticket_id}/assignment")
def assign_ticket(
    ticket_id: str,
    request: TicketAssignmentRequest,
    current_user: dict = Depends(require_admin),
) -> dict[str, Any]:
    assigned_agent = request.assigned_agent
    try:
        ticket = database.tickets.find_one(
            {"ticket_id": ticket_id, **LIVE_TICKETS_QUERY},
            {
                "_id": 0,
                "ticket_id": 1,
                "customer_id": 1,
                "subject": 1,
                "assigned_agent": 1,
                "assignment_event_id": 1,
            },
        )
        if ticket is None:
            raise HTTPException(status_code=404, detail="Customer ticket not found.")

        agent = None
        if assigned_agent is not None:
            agent = database.users.find_one(
                {
                    "role": "agent",
                    "full_name": assigned_agent,
                    "is_active": {"$ne": False},
                },
                {"_id": 1, "full_name": 1},
            )
            if agent is None:
                raise HTTPException(status_code=422, detail="Choose an active support agent.")
            assigned_agent = agent["full_name"]

        assignment_event_id = ticket.get("assignment_event_id")
        if ticket.get("assigned_agent") != assigned_agent:
            assignment_event_id = uuid.uuid4().hex
            result = database.tickets.update_one(
                {"ticket_id": ticket_id, **LIVE_TICKETS_QUERY},
                {
                    "$set": {
                        "assigned_agent": assigned_agent,
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                        "assignment_event_id": assignment_event_id,
                    }
                },
            )
            if not result.matched_count:
                raise HTTPException(status_code=404, detail="Customer ticket not found.")

        if assigned_agent and ticket.get("customer_id"):
            if assignment_event_id is None:
                assignment_event_id = uuid.uuid4().hex
                database.tickets.update_one(
                    {"ticket_id": ticket_id, **LIVE_TICKETS_QUERY},
                    {"$set": {"assignment_event_id": assignment_event_id}},
                )
            existing_notification = database.notifications.find_one(
                {"assignment_event_id": assignment_event_id},
                {"_id": 1},
            )
            if existing_notification is None:
                database.notifications.insert_one(
                    {
                        "user_id": ticket["customer_id"],
                        "ticket_id": ticket_id,
                        "event_type": "agent_assigned",
                        "title": "A support agent has been assigned",
                        "message": (
                            f"{assigned_agent} is now handling your ticket "
                            f"“{ticket.get('subject') or ticket_id}”. Reply in the ticket conversation to continue."
                        ),
                        "agent_name": assigned_agent,
                        "assignment_event_id": assignment_event_id,
                        "is_read": False,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
            agent_notification = database.notifications.find_one(
                {
                    "assignment_event_id": assignment_event_id,
                    "event_type": "ticket_assigned",
                    "user_id": str(agent["_id"]),
                },
                {"_id": 1},
            ) if agent is not None else None
            if agent is not None and agent_notification is None:
                database.notifications.insert_one(
                    {
                        "user_id": str(agent["_id"]),
                        "ticket_id": ticket_id,
                        "event_type": "ticket_assigned",
                        "title": f"Ticket assigned to you: {ticket_id}",
                        "message": ticket.get("subject") or "A customer ticket was assigned to you.",
                        "assignment_event_id": assignment_event_id,
                        "is_read": False,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
                )

        _audit(current_user, "ticket_assigned", ticket_id, {"assigned_agent": assigned_agent})
    except HTTPException:
        raise
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Ticket assignment could not be saved.") from exc
    return {"ticket_id": ticket_id, "assigned_agent": assigned_agent}


@router.patch("/team/{member_id}")
def update_team_status(
    member_id: str,
    request: TeamStatusRequest,
    current_user: dict = Depends(require_admin),
) -> dict[str, str]:
    try:
        object_id = ObjectId(member_id)
    except (InvalidId, TypeError) as exc:
        raise HTTPException(status_code=404, detail="Team member not found.") from exc
    try:
        member = database.users.find_one(
            {"_id": object_id, "role": {"$in": ["agent", "admin"]}},
            {"full_name": 1, "role": 1},
        )
        if member is None:
            raise HTTPException(status_code=404, detail="Team member not found.")
        database.users.update_one(
            {"_id": object_id},
            {"$set": {"is_active": request.is_active, "updated_at": datetime.now(timezone.utc).isoformat()}},
        )
        _audit(
            current_user,
            "team_status_changed",
            member["full_name"],
            {"is_active": request.is_active, "role": member["role"]},
        )
    except HTTPException:
        raise
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Team member could not be updated.") from exc
    return {"status": "updated"}


@router.get("/settings/sla")
def get_sla_settings(current_user: dict = Depends(require_admin)) -> dict[str, int]:
    try:
        settings = database.system_settings.find_one({"key": "sla"})
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="SLA settings could not be loaded.") from exc
    return settings["value"] if settings else {
        "first_response_hours": 4,
        "critical": 2,
        "high": 8,
        "medium": 24,
        "low": 72,
    }


@router.put("/settings/sla")
def update_sla_settings(
    request: SLASettingsRequest,
    current_user: dict = Depends(require_admin),
) -> dict[str, int]:
    value = request.model_dump()
    try:
        database.system_settings.update_one(
            {"key": "sla"},
            {"$set": {"key": "sla", "value": value, "updated_at": datetime.now(timezone.utc).isoformat()}},
            upsert=True,
        )
        _audit(current_user, "sla_settings_updated", "SLA policies", value)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="SLA settings could not be saved.") from exc
    return value


@router.get("/settings/categories")
def get_category_settings(current_user: dict = Depends(require_admin)) -> dict[str, Any]:
    try:
        saved = database.system_settings.find_one({"key": "categories"})
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Category settings could not be loaded.") from exc
    if saved is not None:
        return {"categories": saved.get("value", [])}
    return {"categories": [{"name": name, "is_active": True} for name in CATEGORIES]}


@router.put("/settings/categories")
def update_category_settings(
    request: CategorySettingsRequest,
    current_user: dict = Depends(require_admin),
) -> dict[str, Any]:
    categories = [category.model_dump() for category in request.categories]
    names = [category["name"] for category in categories]
    if len(set(names)) != len(names) or set(names) != set(CATEGORIES):
        raise HTTPException(status_code=422, detail="Provide each supported category exactly once.")
    if not any(category["is_active"] for category in categories):
        raise HTTPException(status_code=422, detail="At least one ticket category must remain active.")
    value = sorted(categories, key=lambda category: CATEGORIES.index(category["name"]))
    try:
        database.system_settings.update_one(
            {"key": "categories"},
            {"$set": {"key": "categories", "value": value, "updated_at": datetime.now(timezone.utc).isoformat()}},
            upsert=True,
        )
        _audit(current_user, "categories_updated", "Ticket categories", value)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Category settings could not be saved.") from exc
    return {"categories": value}


@router.get("/settings/integrations")
def get_integration_status(current_user: dict = Depends(require_admin)) -> dict[str, Any]:
    return {
        "password_recovery_email": {
            "configured": bool(app_settings.smtp_host and app_settings.smtp_sender),
            "description": "SMTP sends password reset links only.",
        },
        "ticket_email": {
            "configured": False,
            "description": "Ticket replies are delivered through the customer portal; outbound email is not implemented.",
        },
        "groq_ai": {
            "configured": bool(app_settings.groq_api_key),
            "description": "Groq is used for ticket analysis and reply drafts.",
        },
        "crm": {
            "configured": False,
            "description": "No CRM connector is configured.",
        },
        "slack": {
            "configured": False,
            "description": "No Slack connector is configured.",
        },
    }


@router.get("/analytics")
def get_admin_analytics(
    date_from: date | None = None,
    date_to: date | None = None,
    category: str | None = None,
    priority: str | None = None,
    status: str | None = None,
    agent: str | None = None,
    source: str | None = None,
    current_user: dict = Depends(require_admin),
) -> dict[str, Any]:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="Start date must be on or before end date.")
    if source and source not in {"live", "manual"}:
        raise HTTPException(status_code=422, detail="Choose a valid ticket source.")
    if any(
        value is not None and len(value) > max_length
        for value, max_length in (
            (category, 100),
            (priority, 30),
            (status, 50),
            (agent, 100),
        )
    ):
        raise HTTPException(status_code=422, detail="An analytics filter is too long.")
    try:
        stored_records = list(database.tickets.find(LIVE_TICKETS_QUERY))
        records = []
        for record in stored_records:
            created = _parse_time(record.get("created_at"))
            if date_from and (created is None or created.date() < date_from):
                continue
            if date_to and (created is None or created.date() > date_to):
                continue
            if category and record.get("category") != category:
                continue
            if priority and record.get("priority") != priority:
                continue
            if status and record.get("status") != status:
                continue
            if agent and record.get("assigned_agent") != agent:
                continue
            record_source = record.get("source") or record.get("data_source") or "live"
            if source and record_source != source:
                continue
            records.append(record)
        categories = {}
        priorities = {}
        statuses = {}
        sentiments = {}
        agents = {}
        for record in records:
            for value, counts in (
                (record.get("category"), categories),
                (record.get("priority"), priorities),
                (record.get("status"), statuses),
                (record.get("sentiment"), sentiments),
            ):
                if value:
                    counts[value] = counts.get(value, 0) + 1
            assigned_agent = record.get("assigned_agent") or "Unassigned"
            agents[assigned_agent] = agents.get(assigned_agent, 0) + 1
        resolved_statuses = {"Resolved", "Closed"}
        active_statuses = {"Open", "In Progress", "Waiting for Customer"}
        resolution_hours = []
        first_response_minutes = []
        for record in records:
            created = _parse_time(record.get("created_at"))
            resolved_at = _parse_time(record.get("resolved_at"))
            responded_at = _parse_time(record.get("first_response_at"))
            if created and resolved_at and record.get("status") in resolved_statuses:
                resolution_hours.append(max(0, (resolved_at - created).total_seconds() / 3600))
            if created and responded_at:
                first_response_minutes.append(max(0, (responded_at - created).total_seconds() / 60))
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Analytics data could not be loaded.") from exc
    return {
        "total_tickets": len(records),
        "open_tickets": sum(record.get("status") in active_statuses for record in records),
        "resolved_tickets": sum(record.get("status") in resolved_statuses for record in records),
        "average_resolution_hours": round(fmean(resolution_hours), 1) if resolution_hours else None,
        "average_first_response_minutes": round(fmean(first_response_minutes), 1) if first_response_minutes else None,
        "source_counts": {
            "live": sum(
                (record.get("source") or record.get("data_source") or "live") == "live"
                for record in records
            ),
            "manual": sum(
                (record.get("source") or record.get("data_source")) == "manual"
                for record in records
            ),
        },
        "agents": [{"name": name, "count": count} for name, count in sorted(agents.items())],
        "categories": [{"name": name, "count": count} for name, count in categories.items()],
        "priorities": [{"name": name, "count": count} for name, count in priorities.items()],
        "statuses": [{"name": name, "count": count} for name, count in statuses.items()],
        "sentiments": [{"name": name, "count": count} for name, count in sentiments.items()],
    }


@router.get("/audit")
def list_audit_logs(current_user: dict = Depends(require_admin)) -> dict[str, Any]:
    try:
        logs = list(
            database.audit_logs.find(
                {},
                {
                    "_id": 1,
                    "actor_name": 1,
                    "action": 1,
                    "target": 1,
                    "metadata": 1,
                    "created_at": 1,
                },
            ).sort("created_at", -1).limit(200)
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Audit logs could not be loaded.") from exc
    for log in logs:
        log["_id"] = str(log["_id"])
    return {"logs": logs}
