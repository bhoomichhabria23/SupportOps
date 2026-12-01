import asyncio
from io import BytesIO
from types import SimpleNamespace

import httpx
import pytest
from bson import ObjectId
from pymongo.errors import PyMongoError

from app.main import app
from app.routes import tickets
from app.services import tickets as ticket_service
from app.services.tickets import TicketListUnavailable


class FakeTicketCollection:
    def __init__(self):
        self.documents = []
        self.should_fail = False

    def find(self, query, projection):
        if self.should_fail:
            raise PyMongoError("database unavailable")
        return FakeCursor([
            document
            for document in self.documents
            if self.matches(document, query)
        ])

    def find_one(self, query, projection=None):
        if self.should_fail:
            raise PyMongoError("database unavailable")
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
        return all(
            any(cls.matches(document, branch) for branch in value)
            if key == "$or"
            else document.get(key) == value
            for key, value in query.items()
        )

    def insert_one(self, document):
        if self.should_fail:
            raise PyMongoError("database unavailable")
        self.documents.append(document)
        return SimpleNamespace(inserted_id=ObjectId())

    def update_one(self, query, update, upsert=False):
        if self.should_fail:
            raise PyMongoError("database unavailable")
        document = self.find_one(query)
        if document is None and upsert:
            document = update.get("$setOnInsert", {}).copy()
            self.documents.append(document)
        if document is None:
            return SimpleNamespace(matched_count=0)
        document.update(update.get("$set", {}))
        return SimpleNamespace(matched_count=1)

    def delete_many(self, query):
        if self.should_fail:
            raise PyMongoError("database unavailable")
        deleted = [document for document in self.documents if self.matches(document, query)]
        self.documents[:] = [
            document for document in self.documents if not self.matches(document, query)
        ]
        return SimpleNamespace(deleted_count=len(deleted))

    def delete_one(self, query):
        if self.should_fail:
            raise PyMongoError("database unavailable")
        document = next(
            (item for item in self.documents if self.matches(item, query)),
            None,
        )
        if document is None:
            return SimpleNamespace(deleted_count=0)
        self.documents.remove(document)
        return SimpleNamespace(deleted_count=1)


class FakeDatabase:
    def __init__(self):
        self.tickets = FakeTicketCollection()
        self.ticket_messages = FakeTicketCollection()
        self.messages = FakeTicketCollection()
        self.notifications = FakeTicketCollection()
        self.ai_analyses = FakeTicketCollection()
        self.ai_approvals = FakeTicketCollection()
        self.sla_history = FakeTicketCollection()
        self.audit_logs = FakeTicketCollection()
        self.users = FakeTicketCollection()


pytestmark = pytest.mark.usefixtures("authenticated_agent")


class FakeCursor(list):
    def sort(self, key, direction=1):
        return FakeCursor(
            sorted(self, key=lambda document: document.get(key, ""), reverse=direction < 0)
        )


class FakeAttachmentBucket:
    def __init__(self):
        self.files = {}

    def upload_from_stream(self, filename, source, metadata):
        file_id = ObjectId()
        self.files[file_id] = {
            "filename": filename,
            "content": source.read(),
            "metadata": metadata,
        }
        return file_id

    def delete(self, file_id):
        self.files.pop(file_id, None)

    def open_download_stream(self, file_id):
        return BytesIO(self.files[file_id]["content"])


def create_response(data=None, files=None):
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.post("/api/tickets", data=data, files=files)

    return asyncio.run(request())


def list_response():
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.get("/api/tickets")

    return asyncio.run(request())


def detail_response(ticket_id):
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.get(f"/api/tickets/{ticket_id}")

    return asyncio.run(request())

def delete_response(ticket_id):
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.delete(f"/api/tickets/{ticket_id}")

    return asyncio.run(request())


def attachment_response(ticket_id, file_id):
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.get(f"/api/tickets/{ticket_id}/attachments/{file_id}")

    return asyncio.run(request())


def patch_response(ticket_id, data):
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.patch(f"/api/tickets/{ticket_id}", json=data)

    return asyncio.run(request())


def reply_response(ticket_id, data):
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.post(f"/api/tickets/{ticket_id}/messages", json=data)

    return asyncio.run(request())


def note_response(ticket_id, data):
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.post(f"/api/tickets/{ticket_id}/notes", json=data)

    return asyncio.run(request())


@pytest.fixture
def ticket_storage(monkeypatch):
    fake_database = FakeDatabase()
    fake_bucket = FakeAttachmentBucket()
    monkeypatch.setattr(tickets, "database", fake_database)
    monkeypatch.setattr(ticket_service, "database", fake_database)
    monkeypatch.setattr(tickets, "attachment_bucket", fake_bucket)
    monkeypatch.setattr(tickets, "customer_attachment_bucket", FakeAttachmentBucket())
    return fake_database, fake_bucket


def valid_ticket():
    return {
        "customer_name": "Jordan Lee",
        "customer_email": "jordan@example.test",
        "category": "Technical Support",
        "subject": "Unable to sync my account",
        "status": "Open",
        "priority": "High",
        "message": "The account has not synced since yesterday.",
    }


def test_create_ticket_stores_record_and_attachment(ticket_storage):
    fake_database, fake_bucket = ticket_storage

    response = create_response(
        data=valid_ticket(),
        files=[("attachments", ("screen.png", b"image bytes", "image/png"))],
    )

    assert response.status_code == 201
    result = response.json()
    saved_ticket = fake_database.tickets.documents[0]
    saved_file = next(iter(fake_bucket.files.values()))
    assert result["ticket_id"] == saved_ticket["ticket_id"]
    assert saved_ticket["source"] == "manual"
    assert saved_ticket["data_source"] == "live"
    assert saved_ticket["attachments"][0]["filename"] == "screen.png"
    assert saved_file["content"] == b"image bytes"
    assert saved_file["metadata"]["ticket_id"] == result["ticket_id"]


def test_create_ticket_rejects_unsupported_attachment(ticket_storage):
    fake_database, fake_bucket = ticket_storage

    response = create_response(
        data=valid_ticket(),
        files=[("attachments", ("script.exe", b"content", "application/octet-stream"))],
    )

    assert response.status_code == 415
    assert fake_database.tickets.documents == []
    assert fake_bucket.files == {}


def test_create_ticket_rejects_oversized_attachment(ticket_storage):
    fake_database, fake_bucket = ticket_storage
    too_large = b"x" * (tickets.MAX_ATTACHMENT_SIZE + 1)

    response = create_response(
        data=valid_ticket(),
        files=[("attachments", ("large.pdf", too_large, "application/pdf"))],
    )

    assert response.status_code == 413
    assert fake_database.tickets.documents == []
    assert fake_bucket.files == {}


def test_create_ticket_reports_storage_failure_and_removes_uploaded_file(ticket_storage):
    fake_database, fake_bucket = ticket_storage
    fake_database.tickets.should_fail = True

    response = create_response(
        data=valid_ticket(),
        files=[("attachments", ("screen.png", b"image bytes", "image/png"))],
    )

    assert response.status_code == 503
    assert "database connection" in response.json()["detail"]
    assert fake_bucket.files == {}


def test_list_tickets_reports_database_unavailable(monkeypatch):
    def fail_to_load():
        raise TicketListUnavailable("Saved tickets are unavailable.")

    monkeypatch.setattr(tickets, "load_ticket_list", fail_to_load)

    response = list_response()

    assert response.status_code == 503
    assert "Saved tickets are unavailable" in response.json()["detail"]


def test_ticket_details_reports_missing_ticket(monkeypatch):
    monkeypatch.setattr(tickets, "load_ticket_detail", lambda ticket_id: None)

    response = detail_response("SUP-2026-MISSING")

    assert response.status_code == 404
    assert response.json()["detail"] == "Ticket not found."


def test_ticket_details_returns_ticket_data(monkeypatch):
    ticket = {
        "ticket_id": "SUP-2026-ABCDEF012345",
        "subject": "Unable to sign in",
        "description": "The sign-in page keeps refreshing.",
        "source": "live",
    }
    monkeypatch.setattr(tickets, "load_ticket_detail", lambda ticket_id: ticket)

    response = detail_response(ticket["ticket_id"])

    assert response.status_code == 200
    assert response.json() == ticket


@pytest.mark.parametrize(
    ("source", "bucket_name"),
    [("manual", "attachment_bucket"), ("live", "customer_attachment_bucket")],
)
def test_agent_can_permanently_delete_ticket_and_related_data(
    ticket_storage,
    monkeypatch,
    source,
    bucket_name,
):
    fake_database, attachment_bucket = ticket_storage
    if bucket_name == "customer_attachment_bucket":
        attachment_bucket = FakeAttachmentBucket()
        monkeypatch.setattr(tickets, bucket_name, attachment_bucket)

    ticket_id = "SUP-2026-DELETE-ME"
    file_id = ObjectId()
    attachment_bucket.files[file_id] = {"content": b"ticket attachment"}
    fake_database.tickets.documents.append(
        {
            "ticket_id": ticket_id,
            "source": source,
            "data_source": "live",
            "attachments": [{"file_id": str(file_id)}],
        }
    )
    related_collections = (
        fake_database.ticket_messages,
        fake_database.messages,
        fake_database.notifications,
        fake_database.ai_analyses,
        fake_database.ai_approvals,
        fake_database.sla_history,
    )
    for collection in related_collections:
        collection.documents.append({"ticket_id": ticket_id})
        collection.documents.append({"ticket_id": "SUP-2026-KEEP"})
    fake_database.audit_logs.documents.extend(
        [{"target": ticket_id}, {"target": "SUP-2026-KEEP"}]
    )

    response = delete_response(ticket_id)

    assert response.status_code == 204
    assert fake_database.tickets.documents == []
    assert file_id not in attachment_bucket.files
    assert all(
        collection.documents == [{"ticket_id": "SUP-2026-KEEP"}]
        for collection in related_collections
    )
    assert fake_database.audit_logs.documents == [{"target": "SUP-2026-KEEP"}]


def test_agent_cannot_delete_missing_ticket(ticket_storage):
    response = delete_response("SUP-2026-MISSING")

    assert response.status_code == 404
    assert response.json()["detail"] == "Ticket not found."


def test_ticket_remains_if_related_data_cleanup_fails(ticket_storage):
    fake_database, _ = ticket_storage
    ticket = {
        "ticket_id": "SUP-2026-RETRY",
        "source": "manual",
        "data_source": "live",
    }
    fake_database.tickets.documents.append(ticket)
    fake_database.ticket_messages.should_fail = True

    response = delete_response(ticket["ticket_id"])

    assert response.status_code == 503
    assert fake_database.tickets.documents == [ticket]


def test_agent_can_update_live_ticket_without_changing_assignment(ticket_storage):
    fake_database, _ = ticket_storage
    ticket = {
        "ticket_id": "SUP-2026-LIVE",
        "customer_name": "Jordan Lee",
        "subject": "Payment question",
        "description": "Please review this charge.",
        "status": "Open",
        "priority": "Medium",
        "assigned_agent": None,
        "data_source": "live",
    }
    fake_database.tickets.documents.append(ticket)

    response = patch_response(
        ticket["ticket_id"],
        {"status": "In Progress"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "In Progress"
    assert response.json()["assigned_agent"] is None
    assert ticket["status"] == "In Progress"


def test_agent_cannot_assign_ticket(ticket_storage):
    response = patch_response(
        "SUP-2026-SAVED",
        {"assigned_agent": "Avery Patel"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Only administrators can assign support agents."


def test_agent_can_update_saved_ticket_without_changing_assignment(ticket_storage):
    fake_database, _ = ticket_storage
    saved_ticket = {
        "ticket_id": "SUP-2026-SAVED",
        "customer_name": "Jordan Lee",
        "subject": "Account access",
        "description": "I cannot sign in.",
        "status": "Open",
        "priority": "Medium",
        "assigned_agent": None,
        "category": "Account and Login",
        "channel": "Web",
        "source": "manual",
    }
    fake_database.tickets.documents.append(saved_ticket)
    response = patch_response(
        saved_ticket["ticket_id"],
        {"status": "In Progress"},
    )

    assert response.status_code == 200
    assert saved_ticket["status"] == "In Progress"
    assert response.json()["assigned_agent"] is None


def test_agent_can_save_internal_reply_for_ticket(ticket_storage):
    fake_database, _ = ticket_storage
    ticket = {
        "ticket_id": "SUP-2026-LIVE",
        "customer_name": "Jordan Lee",
        "subject": "Payment question",
        "description": "Please review this charge.",
        "status": "Open",
        "priority": "Medium",
        "data_source": "live",
    }
    fake_database.tickets.documents.append(ticket)

    response = reply_response(
        ticket["ticket_id"],
        {"body": "I will look into this for you."},
    )

    assert response.status_code == 201
    assert response.json()["messages"][0]["body"] == "I will look into this for you."
    assert fake_database.ticket_messages.documents[0]["author"] == "Avery Patel"
    assert fake_database.ticket_messages.documents[0]["author_role"] == "agent"
    assert fake_database.ticket_messages.documents[0]["internal"] is False


def test_agent_can_add_private_internal_note_without_first_response(ticket_storage):
    fake_database, _ = ticket_storage
    ticket = {
        "ticket_id": "SUP-2026-LIVE",
        "customer_name": "Jordan Lee",
        "subject": "Payment question",
        "description": "Please review this charge.",
        "status": "Open",
        "priority": "Medium",
        "first_response_at": None,
        "data_source": "live",
    }
    fake_database.tickets.documents.append(ticket)

    response = note_response(
        ticket["ticket_id"],
        {"body": "Check the payment provider before replying."},
    )

    assert response.status_code == 201
    assert response.json()["messages"][0]["internal"] is True
    assert fake_database.ticket_messages.documents[0]["internal"] is True
    assert ticket["first_response_at"] is None


def test_agent_can_open_pdf_uploaded_by_customer(ticket_storage, monkeypatch):
    fake_database, _ = ticket_storage
    file_id = ObjectId()
    fake_database.tickets.documents.append(
        {
            "ticket_id": "SUP-2026-CUSTOMER",
            "customer_id": "customer-id",
            "attachments": [
                {
                    "file_id": str(file_id),
                    "filename": "login_issue.pdf",
                    "content_type": "application/pdf",
                }
            ],
        }
    )
    customer_bucket = FakeAttachmentBucket()
    customer_bucket.files[file_id] = {
        "filename": "login_issue.pdf",
        "content": b"%PDF-1.7 sample",
        "metadata": {},
    }
    monkeypatch.setattr(tickets, "customer_attachment_bucket", customer_bucket)

    response = attachment_response("SUP-2026-CUSTOMER", file_id)

    assert response.status_code == 200
    assert response.content == b"%PDF-1.7 sample"
    assert response.headers["content-type"] == "application/pdf"
    assert "login_issue.pdf" in response.headers["content-disposition"]


def test_agent_cannot_open_an_attachment_not_linked_to_ticket(ticket_storage, monkeypatch):
    fake_database, _ = ticket_storage
    file_id = ObjectId()
    fake_database.tickets.documents.append(
        {
            "ticket_id": "SUP-2026-CUSTOMER",
            "customer_id": "customer-id",
            "attachments": [{"file_id": str(ObjectId()), "filename": "other.pdf"}],
        }
    )
    monkeypatch.setattr(tickets, "customer_attachment_bucket", FakeAttachmentBucket())

    response = attachment_response("SUP-2026-CUSTOMER", file_id)

    assert response.status_code == 404


def test_agent_actions_reject_invalid_values(ticket_storage):
    update_response = patch_response("SUP-2026-MISSING", {"status": "Queued"})
    reply_result = reply_response(
        "SUP-2026-MISSING",
        {"body": " "},
    )

    assert update_response.status_code == 422
    assert reply_result.status_code == 422
