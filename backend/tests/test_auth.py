import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from bson import ObjectId
from fastapi import HTTPException

from app.main import app
from app.routes import auth, tickets


class FakeCollection:
    def __init__(self):
        self.documents = []

    def find_one(self, query, projection=None):
        for document in self.documents:
            if all(self._matches(document, key, value) for key, value in query.items()):
                return document
        return None

    def find(self, query, projection=None):
        return [
            document
            for document in self.documents
            if all(self._matches(document, key, value) for key, value in query.items())
        ]

    def insert_one(self, document):
        document["_id"] = ObjectId()
        self.documents.append(document)
        return SimpleNamespace(inserted_id=document["_id"])

    def delete_one(self, query):
        match = self.find_one(query)
        if match:
            self.documents.remove(match)

    def delete_many(self, query):
        matches = [document for document in self.documents if all(
            self._matches(document, key, value) for key, value in query.items()
        )]
        for document in matches:
            self.documents.remove(document)
        return SimpleNamespace(deleted_count=len(matches))

    def update_one(self, query, update, upsert=False):
        match = self.find_one(query)
        if match is None:
            if not upsert:
                return SimpleNamespace(matched_count=0)
            match = dict(update.get("$setOnInsert", {}))
            match.update(query)
            self.documents.append(match)
        if "$set" in update:
            match.update(update["$set"])
        return SimpleNamespace(matched_count=1)

    @staticmethod
    def _matches(document, key, expected):
        value = document.get(key)
        if isinstance(expected, dict):
            if "$gt" in expected:
                return value is not None and value > expected["$gt"]
            if "$ne" in expected:
                return value != expected["$ne"]
        return value == expected


class FakeDatabase:
    def __init__(self):
        self.users = FakeCollection()
        self.sessions = FakeCollection()
        self.login_attempts = FakeCollection()


@pytest.fixture
def auth_storage(monkeypatch):
    fake_database = FakeDatabase()
    monkeypatch.setattr(auth, "database", fake_database)
    monkeypatch.setattr(tickets, "database", fake_database)
    monkeypatch.setattr(auth.settings, "agent_invite_code", "local-test-invite")
    monkeypatch.setattr(auth.settings, "admin_invite_code", "local-test-admin")
    return fake_database


def test_public_registration_cannot_create_agents(auth_storage):
    async def flow():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/auth/register",
                json={
                    "full_name": "Alex Agent",
                    "email": "alex@example.test",
                    "password": "secure-password-123",
                    "role": "agent",
                    "invite_code": "some-code",
                },
            )
            return response

    response = asyncio.run(flow())

    assert response.status_code == 422
    assert auth_storage.users.documents == []


def test_public_registration_cannot_create_admin(auth_storage):
    async def flow():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(
                "/api/auth/register",
                json={
                    "full_name": "Avery Admin",
                    "email": "avery.admin@example.test",
                    "password": "secure-password-123",
                    "role": "admin",
                    "invite_code": "anything",
                },
            )

    response = asyncio.run(flow())

    assert response.status_code == 422


def test_login_throttle_handles_naive_mongo_datetime(monkeypatch):
    locked_until = (datetime.now(timezone.utc) + timedelta(minutes=5)).replace(tzinfo=None)
    monkeypatch.setattr(
        auth,
        "database",
        SimpleNamespace(
            login_attempts=SimpleNamespace(
                find_one=lambda query: {"locked_until": locked_until},
            ),
        ),
    )

    with pytest.raises(HTTPException) as exc_info:
        auth._check_login_throttle("agent@example.test")

    assert exc_info.value.status_code == 429


def test_admin_guard_rejects_customer_and_agent():
    for role in ("customer", "agent"):
        try:
            auth.require_admin({"role": role})
            assert False, f"{role} should not pass the admin guard"
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 403


def test_customer_cannot_access_agent_apis_or_select_agent_role(auth_storage):
    async def flow():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            registration = await client.post(
                "/api/auth/register",
                json={
                    "full_name": "Casey Customer",
                    "email": "casey@example.test",
                    "password": "secure-password-123",
                    "role": "customer",
                },
            )
            agent_api = await client.get("/api/agents")
            incorrect_role = await client.post(
                "/api/auth/login",
                json={
                    "email": "casey@example.test",
                    "password": "secure-password-123",
                    "role": "agent",
                },
            )
            incorrect_password = await client.post(
                "/api/auth/login",
                json={
                    "email": "casey@example.test",
                    "password": "incorrect-password",
                    "role": "customer",
                },
            )
            logout = await client.post("/api/auth/logout")
            login = await client.post(
                "/api/auth/login",
                json={
                    "email": "casey@example.test",
                    "password": "secure-password-123",
                    "role": "customer",
                },
            )
            return registration, agent_api, incorrect_role, incorrect_password, logout, login

    registration, agent_api, incorrect_role, incorrect_password, logout, login = asyncio.run(flow())

    assert registration.status_code == 201
    assert registration.json()["user"]["role"] == "customer"
    assert agent_api.status_code == 403
    assert incorrect_role.status_code == 401
    assert incorrect_password.status_code == 401
    assert logout.status_code == 200
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "customer"


def test_agent_session_protects_workspace_and_logout_revokes_access(auth_storage):
    agent = {
        "_id": ObjectId(),
        "full_name": "Alex Agent",
        "email": "alex@example.test",
        "password_hash": auth._hash_password("secure-password-123"),
        "role": "agent",
        "is_active": True,
    }
    auth_storage.users.documents.append(agent)

    async def flow():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            unauthenticated = await client.get("/api/dashboard")
            registration = await client.post(
                "/api/auth/login",
                json={
                    "email": "alex@example.test",
                    "password": "secure-password-123",
                    "role": "agent",
                },
            )
            profile = await client.get("/api/auth/me")
            agents = await client.get("/api/agents")
            logout = await client.post("/api/auth/logout")
            revoked = await client.get("/api/agents")
            return unauthenticated, registration, profile, agents, logout, revoked

    unauthenticated, registration, profile, agents, logout, revoked = asyncio.run(flow())

    assert unauthenticated.status_code == 401
    assert registration.status_code == 200
    assert profile.status_code == 200
    assert profile.json()["user"]["full_name"] == "Alex Agent"
    assert profile.json()["user"]["role"] == "agent"
    assert agents.status_code == 200
    assert "Alex Agent" in agents.json()["agents"]
    assert logout.status_code == 200
    assert revoked.status_code == 401


def test_inactive_accounts_cannot_sign_in_or_keep_existing_sessions(auth_storage):
    user = {
        "_id": ObjectId(),
        "full_name": "Inactive Agent",
        "email": "inactive@example.test",
        "password_hash": auth._hash_password("secure-password-123"),
        "role": "agent",
        "is_active": False,
    }
    auth_storage.users.documents.append(user)

    async def flow():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            login = await client.post(
                "/api/auth/login",
                json={
                    "email": user["email"],
                    "password": "secure-password-123",
                    "role": "agent",
                },
            )
            return login

    assert asyncio.run(flow()).status_code == 401


def test_deactivated_user_session_is_rejected(auth_storage):
    user = {
        "_id": ObjectId(),
        "full_name": "Avery Agent",
        "email": "avery@example.test",
        "password_hash": auth._hash_password("secure-password-123"),
        "role": "agent",
        "is_active": True,
    }
    auth_storage.users.documents.append(user)

    async def flow():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            login = await client.post(
                "/api/auth/login",
                json={
                    "email": user["email"],
                    "password": "secure-password-123",
                    "role": "agent",
                },
            )
            user["is_active"] = False
            current_user = await client.get("/api/auth/me")
            return login, current_user

    login, current_user = asyncio.run(flow())
    assert login.status_code == 200
    assert current_user.status_code == 401
