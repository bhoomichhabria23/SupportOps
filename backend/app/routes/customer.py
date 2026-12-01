import re
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from gridfs import GridFSBucket
from pydantic import BaseModel, ConfigDict, Field
from pymongo.errors import PyMongoError

from app.database import database
from app.routes.auth import require_customer
from app.services.ticket_options import get_active_categories

router = APIRouter(prefix="/customer", dependencies=[Depends(require_customer)])
attachment_bucket = GridFSBucket(database, bucket_name="customer_ticket_attachments")

MAX_ATTACHMENT_COUNT = 5
MAX_ATTACHMENT_SIZE = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".txt", ".csv", ".docx", ".xlsx"}


class ReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1, max_length=10000)


class RatingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rating: int = Field(ge=1, le=5)


def _ticket_projection() -> dict[str, int]:
    return {
        "_id": 0,
        "ticket_id": 1,
        "subject": 1,
        "description": 1,
        "category": 1,
        "priority": 1,
        "status": 1,
        "assigned_agent": 1,
        "created_at": 1,
        "updated_at": 1,
        "resolved_at": 1,
        "customer_satisfaction": 1,
        "attachments": 1,
        "data_source": 1,
    }


@router.get("/categories")
def list_customer_categories(current_user: dict = Depends(require_customer)) -> dict[str, list[str]]:
    try:
        return {"categories": get_active_categories(database)}
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Ticket categories could not be loaded.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Ticket category settings are invalid.") from exc


@router.post("/tickets", status_code=201)
def create_customer_ticket(
    subject: str = Form(...),
    description: str = Form(...),
    category: str = Form(...),
    attachments: list[UploadFile] | None = File(default=None),
    current_user: dict = Depends(require_customer),
) -> dict[str, Any]:
    subject = subject.strip()
    description = description.strip()
    if not subject or len(subject) > 150:
        raise HTTPException(status_code=422, detail="Enter a subject up to 150 characters.")
    if not description or len(description) > 10000:
        raise HTTPException(status_code=422, detail="Enter a description up to 10,000 characters.")
    try:
        valid_categories = get_active_categories(database)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Ticket categories could not be loaded.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Ticket category settings are invalid.") from exc
    if category not in valid_categories:
        raise HTTPException(status_code=422, detail="Choose a valid ticket category.")

    now = datetime.now(timezone.utc)
    ticket_id = f"SUP-{now.year}-{uuid.uuid4().hex[:12].upper()}"
    attachment_records = []
    stored_ids = []
    try:
        for upload in (attachments or [])[:MAX_ATTACHMENT_COUNT]:
            filename = re.split(r"[\\/]", upload.filename or "")[-1].strip()
            extension = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
            if not filename or extension not in ALLOWED_EXTENSIONS:
                raise HTTPException(status_code=415, detail="Unsupported attachment type.")
            content = upload.file.read(MAX_ATTACHMENT_SIZE + 1)
            if len(content) > MAX_ATTACHMENT_SIZE:
                raise HTTPException(status_code=413, detail=f"Attachment exceeds 5 MB: {filename}")
            if not content:
                raise HTTPException(status_code=422, detail=f"Attachment is empty: {filename}")
            file_id = attachment_bucket.upload_from_stream(
                f"{ticket_id}/{uuid.uuid4().hex}",
                BytesIO(content),
                metadata={"ticket_id": ticket_id, "original_filename": filename, "content_type": upload.content_type},
            )
            stored_ids.append(file_id)
            attachment_records.append(
                {"file_id": str(file_id), "filename": filename, "content_type": upload.content_type, "size": len(content)}
            )

        database.tickets.insert_one(
            {
                "ticket_id": ticket_id,
                "customer_id": current_user["id"],
                "customer_name": current_user["full_name"],
                "customer_email": current_user["email"],
                "subject": subject,
                "description": description,
                "category": category,
                "priority": "Medium",
                "status": "Open",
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
                "data_source": "live",
                "source": "live",
                "attachments": attachment_records,
            }
        )
        admins = database.users.find(
            {"role": "admin", "is_active": {"$ne": False}},
            {"_id": 1},
        )
        for admin_user in admins:
            database.notifications.insert_one(
                {
                    "user_id": str(admin_user["_id"]),
                    "ticket_id": ticket_id,
                    "event_type": "ticket_created",
                    "title": f"New ticket needs assignment: {ticket_id}",
                    "message": f"{current_user['full_name']} submitted “{subject}”.",
                    "is_read": False,
                    "created_at": now.isoformat(),
                }
            )
    except HTTPException:
        for file_id in stored_ids:
            try:
                attachment_bucket.delete(file_id)
            except PyMongoError:
                pass
        raise
    except PyMongoError as exc:
        for file_id in stored_ids:
            try:
                attachment_bucket.delete(file_id)
            except PyMongoError:
                pass
        raise HTTPException(status_code=503, detail="Ticket could not be saved.") from exc

    return {"ticket_id": ticket_id, "status": "created"}


@router.get("/tickets")
def list_customer_tickets(current_user: dict = Depends(require_customer)) -> dict[str, Any]:
    try:
        tickets = list(
            database.tickets.find(
                {"customer_id": current_user["id"], "data_source": "live"},
                _ticket_projection(),
            ).sort("created_at", -1)
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Tickets could not be loaded.") from exc
    return {"tickets": tickets, "total": len(tickets)}


@router.get("/tickets/{ticket_id}")
def get_customer_ticket(ticket_id: str, current_user: dict = Depends(require_customer)) -> dict[str, Any]:
    try:
        ticket = database.tickets.find_one(
            {"ticket_id": ticket_id, "customer_id": current_user["id"], "data_source": "live"},
            _ticket_projection(),
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Ticket could not be loaded.") from exc
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    try:
        messages = list(
            database.ticket_messages.find(
                {"ticket_id": ticket_id, "internal": {"$ne": True}},
                {"_id": 0, "message_id": 1, "author": 1, "author_role": 1, "body": 1, "created_at": 1},
            ).sort("created_at", 1)
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Conversation could not be loaded.") from exc
    ticket["messages"] = messages
    return ticket


@router.post("/tickets/{ticket_id}/messages", status_code=201)
def add_customer_reply(ticket_id: str, request: ReplyRequest, current_user: dict = Depends(require_customer)) -> dict[str, str]:
    body = request.body.strip()
    if not body:
        raise HTTPException(status_code=422, detail="Enter a reply.")
    try:
        ticket = database.tickets.find_one(
            {"ticket_id": ticket_id, "customer_id": current_user["id"], "data_source": "live"},
            {"ticket_id": 1, "status": 1, "assigned_agent": 1},
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Ticket could not be loaded.") from exc
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    now = datetime.now(timezone.utc).isoformat()
    message = {
        "message_id": uuid.uuid4().hex,
        "ticket_id": ticket_id,
        "author": current_user["full_name"],
        "author_role": "customer",
        "body": body,
        "created_at": now,
        "internal": False,
    }
    try:
        database.ticket_messages.insert_one(message)
        was_resolved = ticket.get("status") in {"Resolved", "Closed"}
        database.tickets.update_one(
            {"ticket_id": ticket_id, "customer_id": current_user["id"]},
            {
                "$set": {
                    "status": "Open" if was_resolved else ticket.get("status", "Open"),
                    "updated_at": now,
                    **({"reopened_at": now} if was_resolved else {}),
                }
            },
        )
        if ticket.get("assigned_agent"):
            recipients = list(database.users.find(
                {
                    "role": "agent",
                    "full_name": ticket["assigned_agent"],
                    "is_active": {"$ne": False},
                },
                {"_id": 1},
            ))
        else:
            recipients = list(database.users.find(
                {"role": {"$in": ["agent", "admin"]}, "is_active": {"$ne": False}},
                {"_id": 1},
            ))
        if not recipients:
            recipients = list(
                database.users.find(
                    {"role": "admin", "is_active": {"$ne": False}},
                    {"_id": 1},
                )
            )
        for recipient in recipients:
            database.notifications.insert_one(
                {
                    "user_id": str(recipient["_id"]),
                    "ticket_id": ticket_id,
                    "event_type": "customer_replied",
                    "title": f"Customer replied to {ticket_id}",
                    "message": f"{current_user['full_name']} added a message to the ticket.",
                    "is_read": False,
                    "created_at": now,
                }
            )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Reply could not be saved.") from exc
    return {"status": "saved", "created_at": now}


@router.post("/tickets/{ticket_id}/rating")
def rate_customer_ticket(ticket_id: str, request: RatingRequest, current_user: dict = Depends(require_customer)) -> dict[str, Any]:
    try:
        result = database.tickets.update_one(
            {"ticket_id": ticket_id, "customer_id": current_user["id"], "data_source": "live", "status": {"$in": ["Resolved", "Closed"]}},
            {"$set": {"customer_satisfaction": request.rating, "updated_at": datetime.now(timezone.utc).isoformat()}},
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Rating could not be saved.") from exc
    if not result.matched_count:
        raise HTTPException(status_code=404, detail="Resolved ticket not found.")
    return {"status": "rated", "rating": request.rating}


@router.get("/notifications")
def list_notifications(current_user: dict = Depends(require_customer)) -> dict[str, Any]:
    try:
        items = list(
            database.notifications.find(
                {"user_id": current_user["id"]},
                {"_id": 1, "ticket_id": 1, "event_type": 1, "title": 1, "message": 1, "is_read": 1, "created_at": 1},
            ).sort("created_at", -1)
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Notifications could not be loaded.") from exc
    for item in items:
        item["_id"] = str(item["_id"])
    return {"notifications": items, "unread": sum(not item["is_read"] for item in items)}


@router.patch("/notifications/{notification_id}")
def mark_notification_read(notification_id: str, current_user: dict = Depends(require_customer)) -> dict[str, str]:
    try:
        object_id = ObjectId(notification_id)
    except (InvalidId, TypeError) as exc:
        raise HTTPException(status_code=404, detail="Notification not found.") from exc
    try:
        result = database.notifications.update_one(
            {"_id": object_id, "user_id": current_user["id"]},
            {"$set": {"is_read": True}},
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Notification could not be updated.") from exc
    if not result.matched_count:
        raise HTTPException(status_code=404, detail="Notification not found.")
    return {"status": "read"}
