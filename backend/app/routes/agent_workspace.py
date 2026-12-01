import logging
from datetime import datetime, timezone
from typing import Any, Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from pymongo.errors import PyMongoError

from app.database import database
from app.routes.auth import require_agent
from app.services.agent_ai import (
    AIResponseInvalid,
    AIServiceUnavailable,
    find_similar_tickets,
    generate_reply_draft,
    generate_ticket_insights,
)
from app.services.agent_workspace import (
    AgentWorkspaceUnavailable,
    build_agent_analytics,
    build_agent_overview,
    build_sla_report,
    escalate_ticket,
    load_agent_records,
)
from app.services.dashboard import DashboardDataUnavailable, load_dashboard_data
from app.services.tickets import TicketDetailUnavailable, load_ticket_detail
from app.services.knowledge import KnowledgeUnavailable, retrieve_chunks

router = APIRouter(dependencies=[Depends(require_agent)])
logger = logging.getLogger(__name__)


class AIReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject"]
    body: str = Field(default="", max_length=10000)


def _load_ticket_for_ai(ticket_id: str) -> dict[str, Any]:
    try:
        ticket = load_ticket_detail(ticket_id)
    except TicketDetailUnavailable as exc:
        logger.error("Ticket context for AI is unavailable: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return ticket


@router.get("/agents/overview", tags=["agent workspace"])
def get_agent_overview(current_user: dict = Depends(require_agent)) -> dict[str, Any]:
    try:
        dashboard = load_dashboard_data()
        records = load_agent_records()
        overview = build_agent_overview(records, current_user["full_name"])
    except (DashboardDataUnavailable, AgentWorkspaceUnavailable) as exc:
        logger.error("Agent dashboard is unavailable: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        logger.error("Agent dashboard contains invalid ticket data: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Agent dashboard data contains an invalid ticket timestamp.",
        ) from exc

    dashboard["total_tickets"] = overview["total_tickets"]
    dashboard["metrics"].update(overview["metrics"])
    dashboard["priority_queue"] = overview["priority_queue"]
    dashboard["tickets_by_category"] = overview["tickets_by_category"]
    dashboard["volume_by_month"] = overview["volume_by_month"]
    dashboard["activity_feed"] = overview["activity_feed"]
    dashboard["recent_customers"] = overview["recent_customers"]
    dashboard["agent_name"] = current_user["full_name"]
    return dashboard


@router.get("/agents/sla", tags=["agent workspace"])
def get_sla_report() -> dict[str, Any]:
    try:
        return build_sla_report(load_agent_records())
    except AgentWorkspaceUnavailable as exc:
        logger.error("SLA report is unavailable: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        logger.error("SLA report contains invalid ticket data: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="SLA data contains an invalid ticket timestamp.",
        ) from exc


@router.get("/agents/sla/{ticket_id}/history", tags=["agent workspace"])
def get_sla_history(
    ticket_id: str,
    current_user: dict = Depends(require_agent),
) -> dict[str, Any]:
    try:
        ticket = database.tickets.find_one(
            {"ticket_id": ticket_id, "$or": [{"data_source": "live"}, {"source": "manual"}]},
            {"_id": 0, "ticket_id": 1},
        )
        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found.")
        history = list(
            database.sla_history.find(
                {"ticket_id": ticket_id},
                {
                    "_id": 1,
                    "event_type": 1,
                    "stage": 1,
                    "status": 1,
                    "deadline": 1,
                    "changes": 1,
                    "created_at": 1,
                },
            ).sort("created_at", -1)
        )
    except HTTPException:
        raise
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="SLA history could not be loaded.") from exc
    for event in history:
        event["_id"] = str(event["_id"])
    return {"ticket_id": ticket_id, "history": history}


@router.post("/agents/sla/{ticket_id}/escalate", tags=["agent workspace"])
def post_escalation(
    ticket_id: str,
    current_user: dict = Depends(require_agent),
) -> dict[str, str]:
    try:
        result = escalate_ticket(ticket_id, current_user["full_name"])
    except AgentWorkspaceUnavailable as exc:
        logger.error("Ticket escalation failed: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return result


@router.get("/agents/analytics", tags=["agent workspace"])
def get_agent_analytics() -> dict[str, Any]:
    try:
        return build_agent_analytics(load_agent_records())
    except AgentWorkspaceUnavailable as exc:
        logger.error("Agent analytics are unavailable: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        logger.error("Agent analytics contain invalid ticket data: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Analytics data contains an invalid ticket timestamp.",
        ) from exc


@router.post("/tickets/{ticket_id}/insights", tags=["AI assistance"])
async def post_ticket_insights(
    ticket_id: str,
    current_user: dict = Depends(require_agent),
) -> dict[str, Any]:
    ticket = _load_ticket_for_ai(ticket_id)
    try:
        insights = await generate_ticket_insights(ticket)
        duplicate_matches = find_similar_tickets(ticket)
        insights["duplicate_matches"] = duplicate_matches
        insights["duplicate_candidates"] = [
            match["ticket_id"] for match in duplicate_matches
        ]
        created_at = datetime.now(timezone.utc).isoformat()
        result = database.ai_analyses.insert_one(
            {
                "ticket_id": ticket_id,
                "analysis": insights,
                "created_at": created_at,
                "created_by": current_user["id"],
            }
        )
    except AIServiceUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIResponseInvalid as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except PyMongoError as exc:
        logger.error("Ticket insights could not be saved (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Ticket insights could not be saved. Check the SupportOps database connection.",
        ) from exc
    return {
        "analysis_id": str(result.inserted_id),
        "ticket_id": ticket_id,
        "created_at": created_at,
        "analysis": insights,
    }


@router.post("/tickets/{ticket_id}/ai-drafts", status_code=201, tags=["AI assistance"])
async def post_ticket_ai_draft(
    ticket_id: str,
    current_user: dict = Depends(require_agent),
) -> dict[str, Any]:
    ticket = _load_ticket_for_ai(ticket_id)
    try:
        try:
            rag_sources = retrieve_chunks(
                f"{ticket.get('subject', '')} {ticket.get('description', '')}",
                limit=5,
            )
            rag_status = "grounded" if rag_sources else "no_relevant_sources"
        except KnowledgeUnavailable as exc:
            logger.warning("Knowledge retrieval failed for %s (%s)", ticket_id, type(exc).__name__)
            rag_sources = []
            rag_status = "unavailable"
        body = await generate_reply_draft(ticket, rag_sources)
        created_at = datetime.now(timezone.utc).isoformat()
        draft = {
            "ticket_id": ticket_id,
            "subject": ticket["subject"],
            "category": ticket["category"],
            "priority": ticket["priority"],
            "body": body,
            "status": "pending",
            "created_at": created_at,
            "created_by": current_user["id"],
            "reviewed_at": None,
            "reviewed_by": None,
            "delivery_status": "not_sent",
            "rag_sources": rag_sources,
            "rag_status": rag_status,
        }
        result = database.ai_approvals.insert_one(draft)
    except AIServiceUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIResponseInvalid as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except PyMongoError as exc:
        logger.error("AI reply draft could not be saved (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="The AI draft could not be saved. Check the SupportOps database connection.",
        ) from exc

    draft["draft_id"] = str(result.inserted_id)
    draft.pop("_id", None)
    return draft


@router.get("/agents/ai-review", tags=["AI assistance"])
def get_ai_review_queue() -> dict[str, list[dict[str, Any]]]:
    try:
        drafts = list(
            database.ai_approvals.find(
                {"status": "pending"},
                {
                    "_id": 1,
                    "ticket_id": 1,
                    "subject": 1,
                    "category": 1,
                    "priority": 1,
                    "body": 1,
                    "status": 1,
                    "created_at": 1,
                    "delivery_status": 1,
                    "rag_sources": 1,
                    "rag_status": 1,
                },
            )
        )
    except PyMongoError as exc:
        logger.error("AI review queue is unavailable (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="The AI review queue is unavailable. Check the SupportOps database connection.",
        ) from exc

    drafts.sort(key=lambda draft: draft.get("created_at", ""), reverse=True)
    return {
        "drafts": [
            {
                "draft_id": str(draft["_id"]),
                "ticket_id": draft.get("ticket_id", ""),
                "subject": draft.get("subject", ""),
                "category": draft.get("category", ""),
                "priority": draft.get("priority", ""),
                "body": draft.get("body", ""),
                "status": draft.get("status", "pending"),
                "created_at": draft.get("created_at", ""),
                "delivery_status": draft.get("delivery_status", "not_sent"),
                "rag_sources": draft.get("rag_sources", []),
                "rag_status": draft.get("rag_status", "unknown"),
            }
            for draft in drafts
        ]
    }


@router.patch("/agents/ai-review/{draft_id}", tags=["AI assistance"])
def patch_ai_review(
    draft_id: str,
    request: AIReviewRequest,
    current_user: dict = Depends(require_agent),
) -> dict[str, str]:
    try:
        object_id = ObjectId(draft_id)
    except (InvalidId, TypeError) as exc:
        raise HTTPException(status_code=404, detail="AI draft not found.") from exc

    body = request.body.strip()
    if request.action == "approve" and not body:
        raise HTTPException(status_code=422, detail="Edit or confirm the reply before approving it.")

    try:
        draft = database.ai_approvals.find_one(
            {"_id": object_id},
            {"_id": 1, "ticket_id": 1, "status": 1, "delivery_status": 1},
        )
    except PyMongoError as exc:
        logger.error("AI draft could not be loaded (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="The AI draft could not be loaded. Check the SupportOps database connection.",
        ) from exc
    if draft is None:
        raise HTTPException(status_code=404, detail="Pending AI draft not found.")

    if request.action == "approve" and (
        draft.get("status") == "approved"
        and draft.get("delivery_status") == "sent"
    ):
        return {
            "draft_id": draft_id,
            "status": "approved",
            "delivery_status": "sent",
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
        }
    if draft.get("status") != "pending":
        raise HTTPException(status_code=404, detail="Pending AI draft not found.")

    now = datetime.now(timezone.utc).isoformat()
    if request.action == "reject":
        changes = {
            "status": "rejected",
            "reviewed_at": now,
            "reviewed_by": current_user["id"],
        }
        try:
            result = database.ai_approvals.update_one(
                {"_id": object_id, "status": "pending"},
                {"$set": changes},
            )
        except PyMongoError as exc:
            logger.error("AI draft review could not be saved (%s)", type(exc).__name__)
            raise HTTPException(
                status_code=503,
                detail="The AI draft review could not be saved. Check the SupportOps database connection.",
            ) from exc
        if not result.matched_count:
            raise HTTPException(status_code=404, detail="Pending AI draft not found.")
        return {
            "draft_id": draft_id,
            "status": "rejected",
            "delivery_status": "not_sent",
            "reviewed_at": now,
        }

    try:
        ticket = database.tickets.find_one(
            {
                "ticket_id": draft["ticket_id"],
                "$or": [{"data_source": "live"}, {"source": "manual"}],
            },
            {
                "_id": 0,
                "ticket_id": 1,
                "customer_id": 1,
                "subject": 1,
                "first_response_at": 1,
            },
        )
    except PyMongoError as exc:
        logger.error("Ticket for AI draft could not be loaded (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="The customer ticket could not be loaded. Check the database connection.",
        ) from exc
    if ticket is None:
        raise HTTPException(status_code=404, detail="Customer ticket not found.")

    customer_id = ticket.get("customer_id")
    if not customer_id:
        raise HTTPException(
            status_code=409,
            detail="This ticket is not linked to a customer account.",
        )
    try:
        customer = database.users.find_one(
            {"_id": ObjectId(customer_id), "role": "customer"},
            {"_id": 1},
        )
    except (InvalidId, TypeError) as exc:
        raise HTTPException(
            status_code=409,
            detail="This ticket is not linked to a customer account.",
        ) from exc
    except PyMongoError as exc:
        logger.error("Customer account for AI reply could not be loaded (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="The customer account could not be loaded. Check the database connection.",
        ) from exc
    if customer is None:
        raise HTTPException(
            status_code=409,
            detail="This ticket is not linked to an active customer account.",
        )

    message_id = f"ai-{draft_id}"
    try:
        existing_message = database.ticket_messages.find_one(
            {"message_id": message_id},
            {"_id": 1, "body": 1},
        )
        if existing_message is None:
            database.ticket_messages.insert_one(
                {
                    "message_id": message_id,
                    "ai_draft_id": draft_id,
                    "ticket_id": ticket["ticket_id"],
                    "author": current_user["full_name"],
                    "author_role": "agent",
                    "body": body,
                    "created_at": now,
                    "internal": False,
                }
            )
        elif existing_message.get("body") != body:
            database.ticket_messages.update_one(
                {"message_id": message_id},
                {"$set": {"body": body}},
            )

        ticket_changes = {"updated_at": now}
        if not ticket.get("first_response_at"):
            ticket_changes["first_response_at"] = now
        ticket_update = database.tickets.update_one(
            {
                "ticket_id": ticket["ticket_id"],
                "$or": [{"data_source": "live"}, {"source": "manual"}],
            },
            {"$set": ticket_changes},
        )
        if not ticket_update.matched_count:
            raise HTTPException(status_code=404, detail="Customer ticket not found.")

        if database.notifications.find_one({"ai_draft_id": draft_id}, {"_id": 1}) is None:
            database.notifications.insert_one(
                {
                    "ai_draft_id": draft_id,
                    "user_id": customer_id,
                    "ticket_id": ticket["ticket_id"],
                    "event_type": "agent_replied",
                    "title": f"A support agent replied to {ticket['ticket_id']}",
                    "message": f"{current_user['full_name']} replied to your ticket.",
                    "is_read": False,
                    "created_at": now,
                }
            )

        changes = {
            "status": "approved",
            "reviewed_at": now,
            "reviewed_by": current_user["id"],
            "reviewed_body": body,
            "delivery_status": "sent",
        }
        result = database.ai_approvals.update_one(
            {"_id": object_id, "status": "pending"},
            {"$set": changes},
        )
    except HTTPException:
        raise
    except PyMongoError as exc:
        logger.error("Approved AI reply could not be delivered (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="The reply could not be delivered. Retry approval; duplicate messages will be prevented.",
        ) from exc
    if not result.matched_count:
        try:
            latest = database.ai_approvals.find_one(
                {"_id": object_id},
                {"status": 1, "delivery_status": 1, "reviewed_at": 1},
            )
        except PyMongoError as exc:
            raise HTTPException(
                status_code=503,
                detail="Reply delivery status could not be confirmed.",
            ) from exc
        if not latest or latest.get("status") != "approved" or latest.get("delivery_status") != "sent":
            raise HTTPException(status_code=404, detail="Pending AI draft not found.")
        now = latest.get("reviewed_at") or now

    return {
        "draft_id": draft_id,
        "status": "approved",
        "delivery_status": "sent",
        "reviewed_at": now,
    }


@router.post("/agents/ai-review/{draft_id}/regenerate", tags=["AI assistance"])
async def post_regenerate_ai_draft(
    draft_id: str,
    current_user: dict = Depends(require_agent),
) -> dict[str, Any]:
    try:
        object_id = ObjectId(draft_id)
    except (InvalidId, TypeError) as exc:
        raise HTTPException(status_code=404, detail="AI draft not found.") from exc

    try:
        draft = database.ai_approvals.find_one(
            {"_id": object_id, "status": "pending"},
            {"ticket_id": 1},
        )
    except PyMongoError as exc:
        logger.error("AI draft could not be loaded (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="The AI draft could not be loaded. Check the SupportOps database connection.",
        ) from exc
    if draft is None:
        raise HTTPException(status_code=404, detail="Pending AI draft not found.")

    ticket = _load_ticket_for_ai(draft["ticket_id"])
    try:
        try:
            rag_sources = retrieve_chunks(
                f"{ticket.get('subject', '')} {ticket.get('description', '')}",
                limit=5,
            )
            rag_status = "grounded" if rag_sources else "no_relevant_sources"
        except KnowledgeUnavailable as exc:
            logger.warning("Knowledge retrieval failed for %s (%s)", draft["ticket_id"], type(exc).__name__)
            rag_sources = []
            rag_status = "unavailable"
        body = await generate_reply_draft(ticket, rag_sources)
        now = datetime.now(timezone.utc).isoformat()
        result = database.ai_approvals.update_one(
            {"_id": object_id, "status": "pending"},
            {
                "$set": {
                    "body": body,
                    "created_at": now,
                    "created_by": current_user["id"],
                    "rag_sources": rag_sources,
                    "rag_status": rag_status,
                }
            },
        )
    except AIServiceUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIResponseInvalid as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except PyMongoError as exc:
        logger.error("Regenerated AI draft could not be saved (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="The regenerated draft could not be saved. Check the SupportOps database connection.",
        ) from exc
    if not result.matched_count:
        raise HTTPException(status_code=404, detail="Pending AI draft not found.")

    return {
        "draft_id": draft_id,
        "ticket_id": draft["ticket_id"],
        "body": body,
        "rag_sources": rag_sources,
        "rag_status": rag_status,
        "status": "pending",
        "created_at": now,
        "delivery_status": "not_sent",
    }
