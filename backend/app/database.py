from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

from app.config import settings

client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=3000)
database: Database = client[settings.mongodb_database]


def initialize_indexes() -> None:
    database.command("ping")
    database.users.create_index([("email", ASCENDING)], unique=True, name="users_email_unique")
    database.sessions.create_index(
        [("token_hash", ASCENDING)],
        unique=True,
        name="sessions_token_hash_unique",
    )
    database.sessions.create_index(
        [("expires_at", ASCENDING)],
        expireAfterSeconds=0,
        name="sessions_expiry_ttl",
    )
    database.password_reset_tokens.create_index(
        [("token_hash", ASCENDING)],
        unique=True,
        name="password_reset_token_unique",
    )
    database.password_reset_tokens.create_index(
        [("expires_at", ASCENDING)],
        expireAfterSeconds=0,
        name="password_reset_expiry_ttl",
    )
    database.tickets.create_index([("ticket_id", ASCENDING)], unique=True, name="tickets_id_unique")
    database.tickets.create_index(
        [("status", ASCENDING), ("priority", ASCENDING), ("created_at", DESCENDING)],
        name="tickets_status_priority_created",
    )
    database.tickets.create_index(
        [("assigned_agent", ASCENDING), ("status", ASCENDING)],
        name="tickets_agent_status",
    )
    database.tickets.create_index(
        [("customer_id", ASCENDING), ("created_at", DESCENDING)],
        name="tickets_customer_created",
    )
    database.messages.create_index(
        [("ticket_id", ASCENDING), ("created_at", ASCENDING)],
        name="messages_ticket_created",
    )
    database.ticket_messages.create_index(
        [("ticket_id", ASCENDING), ("created_at", ASCENDING)],
        name="ticket_messages_ticket_created",
    )
    database.notifications.create_index(
        [("user_id", ASCENDING), ("is_read", ASCENDING), ("created_at", DESCENDING)],
        name="notifications_user_read_created",
    )
    database.notifications.create_index(
        [("sla_event_key", ASCENDING)],
        unique=True,
        sparse=True,
        name="notifications_sla_event_unique",
    )
    database.ai_analyses.create_index(
        [("ticket_id", ASCENDING), ("created_at", DESCENDING)],
        name="ai_analyses_ticket_created",
    )
    database.ai_approvals.create_index(
        [("ticket_id", ASCENDING), ("created_at", DESCENDING)],
        name="ai_approvals_ticket_created",
    )
    database.knowledge_documents.create_index(
        [("sha256", ASCENDING)],
        unique=True,
        name="knowledge_sha256_unique",
    )
    database.knowledge_documents.create_index(
        [("status", ASCENDING), ("created_at", DESCENDING)],
        name="knowledge_status_created",
    )
    database.login_attempts.create_index(
        [("key", ASCENDING)],
        unique=True,
        name="login_attempts_key_unique",
    )
    database.login_attempts.create_index(
        [("locked_until", ASCENDING)],
        expireAfterSeconds=0,
        name="login_attempts_lock_expiry",
    )
    database.audit_logs.create_index(
        [("entity_type", ASCENDING), ("entity_id", ASCENDING), ("created_at", DESCENDING)],
        name="audit_entity_created",
    )
    database.sla_policies.create_index(
        [("priority", ASCENDING)],
        unique=True,
        name="sla_priority_unique",
    )
    database.sla_history.create_index(
        [("ticket_id", ASCENDING), ("created_at", DESCENDING)],
        name="sla_history_ticket_created",
    )
    database.sla_history.create_index(
        [("event_key", ASCENDING)],
        unique=True,
        sparse=True,
        name="sla_history_event_unique",
    )
