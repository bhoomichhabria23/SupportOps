import logging
import mimetypes
import re
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Any
from urllib.parse import quote

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from gridfs import GridFSBucket
from gridfs.errors import NoFile
from pydantic import BaseModel, ConfigDict
from pymongo.errors import PyMongoError

from app.database import database
from app.routes.auth import require_agent
from app.services.ticket_options import PRIORITIES, STATUSES, get_active_categories
from app.services.tickets import (
    TicketDetailUnavailable,
    TicketListUnavailable,
    TicketMutationUnavailable,
    add_ticket_message,
    load_ticket_detail,
    load_ticket_list,
    update_ticket,
)

router = APIRouter(dependencies=[Depends(require_agent)])
logger = logging.getLogger(__name__)
attachment_bucket = GridFSBucket(database, bucket_name="ticket_attachments")
customer_attachment_bucket = GridFSBucket(database, bucket_name="customer_ticket_attachments")

MAX_ATTACHMENT_COUNT = 5
MAX_ATTACHMENT_SIZE = 5 * 1024 * 1024
ALLOWED_ATTACHMENT_EXTENSIONS = {
    ".csv",
    ".docx",
    ".gif",
    ".jpeg",
    ".jpg",
    ".pdf",
    ".png",
    ".txt",
    ".webp",
    ".xlsx",
}


class TicketUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str | None = None
    priority: str | None = None
    assigned_agent: str | None = None


class TicketReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str


@router.get("/agents", tags=["agents"])
def list_agents() -> dict[str, list[str]]:
    try:
        registered_agents = database.users.find(
            {"role": "agent"},
            {"full_name": 1, "_id": 0},
        )
        agents = {
            user["full_name"]
            for user in registered_agents
            if user.get("full_name")
        }
    except PyMongoError as exc:
        logger.error("Agent list is unavailable (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="The support agent list is unavailable. Check the SupportOps database connection.",
        ) from exc
    return {"agents": sorted(agents)}


@router.get("/agents/categories", tags=["tickets"])
def list_ticket_categories() -> dict[str, list[str]]:
    try:
        return {"categories": get_active_categories(database)}
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Ticket categories could not be loaded.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Ticket category settings are invalid.") from exc


@router.get("/tickets", tags=["tickets"])
def list_tickets() -> dict[str, Any]:
    try:
        return load_ticket_list()
    except TicketListUnavailable as exc:
        logger.error("Ticket list is unavailable: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/tickets/{ticket_id}", tags=["tickets"])
def get_ticket(ticket_id: str) -> dict[str, Any]:
    try:
        ticket = load_ticket_detail(ticket_id)
    except TicketDetailUnavailable as exc:
        logger.error("Ticket details are unavailable: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return ticket


@router.delete("/tickets/{ticket_id}", status_code=204, tags=["tickets"])
def delete_ticket(ticket_id: str) -> Response:
    ticket_query = {
        "ticket_id": ticket_id,
        "$or": [{"data_source": "live"}, {"source": "manual"}],
    }
    try:
        ticket = database.tickets.find_one(
            ticket_query,
            {"source": 1, "attachments": 1},
        )
    except PyMongoError as exc:
        logger.error("Ticket deletion lookup failed for %s (%s)", ticket_id, type(exc).__name__)
        raise HTTPException(status_code=503, detail="Ticket could not be deleted.") from exc
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    bucket = attachment_bucket if ticket.get("source") == "manual" else customer_attachment_bucket
    try:
        for attachment in ticket.get("attachments", []):
            file_id = attachment.get("file_id")
            if not file_id:
                raise HTTPException(
                    status_code=500,
                    detail="Ticket attachment data is invalid; the ticket was not deleted.",
                )
            try:
                bucket.delete(ObjectId(file_id))
            except NoFile:
                pass

        database.ticket_messages.delete_many({"ticket_id": ticket_id})
        database.messages.delete_many({"ticket_id": ticket_id})
        database.notifications.delete_many({"ticket_id": ticket_id})
        database.ai_analyses.delete_many({"ticket_id": ticket_id})
        database.ai_approvals.delete_many({"ticket_id": ticket_id})
        database.sla_history.delete_many({"ticket_id": ticket_id})
        database.audit_logs.delete_many({"target": ticket_id})
        result = database.tickets.delete_one(ticket_query)
    except (InvalidId, TypeError) as exc:
        logger.error("Ticket attachment ID is invalid for %s", ticket_id)
        raise HTTPException(
            status_code=500,
            detail="Ticket attachment data is invalid; the ticket was not deleted.",
        ) from exc
    except PyMongoError as exc:
        logger.error("Ticket deletion cleanup failed for %s (%s)", ticket_id, type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Ticket cleanup could not be completed. Retry the deletion; related data may have been partially removed.",
        ) from exc

    if not result.deleted_count:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return Response(status_code=204)


@router.get("/tickets/{ticket_id}/attachments/{file_id}", tags=["tickets"])
def download_ticket_attachment(ticket_id: str, file_id: str) -> Response:
    try:
        ticket = database.tickets.find_one(
            {"ticket_id": ticket_id},
            {"_id": 0, "customer_id": 1, "attachments": 1},
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Ticket attachments are unavailable.") from exc
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket attachment not found.")

    attachment = next(
        (item for item in ticket.get("attachments", []) if item.get("file_id") == file_id),
        None,
    )
    if attachment is None:
        raise HTTPException(status_code=404, detail="Ticket attachment not found.")
    try:
        object_id = ObjectId(file_id)
    except (InvalidId, TypeError) as exc:
        raise HTTPException(status_code=404, detail="Ticket attachment not found.") from exc

    bucket = customer_attachment_bucket if ticket.get("customer_id") else attachment_bucket
    try:
        grid_file = bucket.open_download_stream(object_id)
        content = grid_file.read()
        grid_file.close()
    except NoFile as exc:
        raise HTTPException(status_code=404, detail="Ticket attachment not found.") from exc
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Ticket attachment could not be loaded.") from exc

    filename = re.split(r"[\\/]", attachment.get("filename") or "attachment")[-1]
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(filename, safe='')}",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/tickets/{ticket_id}", tags=["tickets"])
def patch_ticket(ticket_id: str, request: TicketUpdateRequest) -> dict[str, Any]:
    updates = request.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="Choose a ticket field to update.")
    if "status" in updates and updates["status"] not in STATUSES:
        raise HTTPException(status_code=422, detail="Choose a valid ticket status.")
    if "priority" in updates and updates["priority"] not in PRIORITIES:
        raise HTTPException(status_code=422, detail="Choose a valid ticket priority.")
    if "assigned_agent" in updates:
        raise HTTPException(status_code=403, detail="Only administrators can assign support agents.")

    try:
        ticket = update_ticket(ticket_id, updates)
    except TicketMutationUnavailable as exc:
        logger.error("Ticket update failed: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except TicketDetailUnavailable as exc:
        logger.error("Updated ticket could not be loaded: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    if "status" in updates or "priority" in updates:
        try:
            live_ticket = database.tickets.find_one(
                {"ticket_id": ticket_id},
                {"customer_id": 1},
            )
            if live_ticket and live_ticket.get("customer_id"):
                event_type = "ticket_status_changed" if "status" in updates else "ticket_priority_changed"
                title = (
                    f"{ticket_id} status updated to {updates['status']}"
                    if "status" in updates
                    else f"{ticket_id} priority updated to {updates['priority']}"
                )
                database.notifications.insert_one(
                    {
                        "user_id": live_ticket["customer_id"],
                        "ticket_id": ticket_id,
                        "event_type": event_type,
                        "title": title,
                        "is_read": False,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
        except PyMongoError as exc:
            logger.error("Ticket update notification could not be saved (%s)", type(exc).__name__)
            raise HTTPException(
                status_code=503,
                detail="Ticket was updated but the customer notification could not be saved.",
            ) from exc
    try:
        audit_logs = getattr(database, "audit_logs", None)
        if audit_logs is not None:
            audit_logs.insert_one(
                {
                    "actor_name": "Support agent",
                    "action": "ticket_updated",
                    "target": ticket_id,
                    "metadata": updates,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            )
    except PyMongoError:
        logger.warning("Ticket update audit log could not be saved.")
    return ticket


@router.post("/tickets/{ticket_id}/messages", status_code=201, tags=["tickets"])
def add_reply(
    ticket_id: str,
    request: TicketReplyRequest,
    current_user: dict = Depends(require_agent),
) -> dict[str, Any]:
    author = current_user["full_name"]
    body = request.body.strip()
    if not body or len(body) > 10000:
        raise HTTPException(status_code=422, detail="Enter a reply (up to 10,000 characters).")

    try:
        ticket = add_ticket_message(ticket_id, author, body)
    except TicketMutationUnavailable as exc:
        logger.error("Ticket reply could not be saved: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except TicketDetailUnavailable as exc:
        logger.error("Saved ticket reply could not be loaded: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    live_ticket = database.tickets.find_one(
        {
            "ticket_id": ticket_id,
            "$or": [{"data_source": "live"}, {"source": "manual"}],
        },
        {"customer_id": 1},
    )
    if live_ticket and live_ticket.get("customer_id"):
        try:
            database.notifications.insert_one(
                {
                    "user_id": live_ticket["customer_id"],
                    "ticket_id": ticket_id,
                    "event_type": "agent_replied",
                    "title": f"A support agent replied to {ticket_id}",
                    "is_read": False,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            )
        except PyMongoError:
            logger.warning("Agent reply notification could not be saved.")
    return ticket


@router.post("/tickets/{ticket_id}/notes", status_code=201, tags=["tickets"])
def add_internal_note(
    ticket_id: str,
    request: TicketReplyRequest,
    current_user: dict = Depends(require_agent),
) -> dict[str, Any]:
    body = request.body.strip()
    if not body or len(body) > 10000:
        raise HTTPException(status_code=422, detail="Enter an internal note (up to 10,000 characters).")
    try:
        ticket = add_ticket_message(ticket_id, current_user["full_name"], body, internal=True)
    except TicketMutationUnavailable as exc:
        logger.error("Internal note could not be saved: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except TicketDetailUnavailable as exc:
        logger.error("Saved internal note could not be loaded: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return ticket


@router.post("/tickets", status_code=201, tags=["tickets"])
def create_ticket(
    customer_name: str = Form(...),
    customer_email: str = Form(default=""),
    category: str = Form(...),
    subject: str = Form(...),
    status: str = Form(default="Open"),
    priority: str = Form(...),
    message: str = Form(...),
    attachments: list[UploadFile] | None = File(default=None),
) -> dict[str, Any]:
    customer_name = customer_name.strip()
    customer_email = customer_email.strip()
    category = category.strip()
    subject = subject.strip()
    message = message.strip()

    if not customer_name or len(customer_name) > 100:
        raise HTTPException(status_code=422, detail="Enter a customer name (up to 100 characters).")
    if customer_email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", customer_email):
        raise HTTPException(status_code=422, detail="Enter a valid customer email address.")
    try:
        valid_categories = get_active_categories(database)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Ticket categories could not be loaded.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Ticket category settings are invalid.") from exc
    if category not in valid_categories:
        raise HTTPException(status_code=422, detail="Choose a valid ticket category.")
    if not subject or len(subject) > 150:
        raise HTTPException(status_code=422, detail="Enter a subject (up to 150 characters).")
    if status not in STATUSES:
        raise HTTPException(status_code=422, detail="Choose a valid ticket status.")
    if priority not in PRIORITIES:
        raise HTTPException(status_code=422, detail="Choose a valid ticket priority.")
    if not message or len(message) > 10000:
        raise HTTPException(status_code=422, detail="Enter a message (up to 10,000 characters).")

    received_attachments = attachments or []
    if len(received_attachments) > MAX_ATTACHMENT_COUNT:
        raise HTTPException(
            status_code=413,
            detail=f"Attach no more than {MAX_ATTACHMENT_COUNT} files.",
        )

    prepared_attachments = []
    for upload in received_attachments:
        original_filename = re.split(r"[\\/]", upload.filename or "")[-1].strip()
        extension = "." + original_filename.rsplit(".", 1)[-1].lower() if "." in original_filename else ""
        if not original_filename or extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
            raise HTTPException(
                status_code=415,
                detail="Use PDF, image, text, CSV, DOCX, or XLSX attachments.",
            )

        content = upload.file.read(MAX_ATTACHMENT_SIZE + 1)
        if len(content) > MAX_ATTACHMENT_SIZE:
            raise HTTPException(
                status_code=413,
                detail=f"Each attachment must be 5 MB or smaller: {original_filename}.",
            )
        if not content:
            raise HTTPException(
                status_code=422,
                detail=f"The attachment is empty: {original_filename}.",
            )

        prepared_attachments.append(
            {
                "filename": original_filename,
                "content": content,
                "content_type": upload.content_type or "application/octet-stream",
            }
        )

    now = datetime.now(timezone.utc)
    ticket_id = f"SUP-{now.year}-{uuid.uuid4().hex[:12].upper()}"
    stored_attachment_ids = []
    attachment_records = []

    try:
        for attachment in prepared_attachments:
            file_id = attachment_bucket.upload_from_stream(
                f"{ticket_id}/{uuid.uuid4().hex}",
                BytesIO(attachment["content"]),
                metadata={
                    "ticket_id": ticket_id,
                    "original_filename": attachment["filename"],
                    "content_type": attachment["content_type"],
                },
            )
            stored_attachment_ids.append(file_id)
            attachment_records.append(
                {
                    "file_id": str(file_id),
                    "filename": attachment["filename"],
                    "content_type": attachment["content_type"],
                    "size": len(attachment["content"]),
                }
            )

        database.tickets.insert_one(
            {
                "ticket_id": ticket_id,
                "customer_id": f"manual-{uuid.uuid4().hex}",
                "customer_name": customer_name,
                "customer_email": customer_email or None,
                "subject": subject,
                "description": message,
                "category": category,
                "priority": priority,
                "status": status,
                "assigned_agent": None,
                "channel": "Web",
                "sentiment": "Neutral",
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
                "first_response_at": None,
                "sla_deadline": None,
                "sla_status": "Pending",
                "resolved_at": None,
                "resolution_summary": None,
                "customer_satisfaction": None,
                "source": "manual",
                "data_source": "live",
                "attachments": attachment_records,
            }
        )
    except PyMongoError as exc:
        for file_id in stored_attachment_ids:
            try:
                attachment_bucket.delete(file_id)
            except PyMongoError as cleanup_error:
                logger.error(
                    "Could not remove a partial ticket attachment (%s)",
                    type(cleanup_error).__name__,
                )
        logger.error("Ticket creation failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Ticket storage is unavailable. Check the SupportOps database connection.",
        ) from exc

    return {
        "ticket_id": ticket_id,
        "status": "created",
        "created_at": now.isoformat(),
        "attachments": [
            {"filename": item["filename"], "size": item["size"]}
            for item in attachment_records
        ],
    }
