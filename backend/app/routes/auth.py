import base64
import hashlib
import hmac
import logging
import re
import secrets
import smtplib
from email.message import EmailMessage
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from bson import ObjectId
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.config import settings
from app.database import database

router = APIRouter(prefix="/auth", tags=["authentication"])
logger = logging.getLogger(__name__)

SESSION_COOKIE_NAME = "supportops_session"
SESSION_DURATION = timedelta(days=7)
PASSWORD_ITERATIONS = 310_000
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=128)
    role: Literal["customer"] = "customer"


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    role: Literal["customer", "agent", "admin"]


class ProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=3, max_length=254)


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)


class PasswordResetConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=20, max_length=256)
    new_password: str = Field(min_length=10, max_length=128)


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return "$".join(
        (
            "pbkdf2_sha256",
            str(PASSWORD_ITERATIONS),
            base64.urlsafe_b64encode(salt).decode("ascii"),
            base64.urlsafe_b64encode(digest).decode("ascii"),
        )
    )


def _verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algorithm, iteration_text, salt_text, digest_text = encoded_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iteration_text)
        if iterations < 100_000 or iterations > 1_000_000:
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected_digest = base64.urlsafe_b64decode(digest_text.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return False

    actual_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(actual_digest, expected_digest)


def _public_user(user: dict) -> dict[str, Any]:
    return {
        "id": str(user["_id"]),
        "full_name": user["full_name"],
        "email": user["email"],
        "role": user["role"],
        "must_change_password": bool(user.get("must_change_password", False)),
    }


def _set_session(response: Response, user: dict) -> None:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + SESSION_DURATION
    try:
        database.sessions.insert_one(
            {
                "user_id": user["_id"],
                "token_hash": hashlib.sha256(token.encode("ascii")).hexdigest(),
                "expires_at": expires_at,
            }
        )
    except PyMongoError as exc:
        logger.error("Could not create an authentication session (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Sign-in is temporarily unavailable. Check the SupportOps database connection.",
        ) from exc

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=int(SESSION_DURATION.total_seconds()),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api",
    )


def get_current_user(
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict:
    if not session_token:
        raise HTTPException(
            status_code=401,
            detail="Sign in to continue.",
            headers={"WWW-Authenticate": "Cookie"},
        )

    token_hash = hashlib.sha256(session_token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    try:
        session = database.sessions.find_one(
            {"token_hash": token_hash, "expires_at": {"$gt": now}}
        )
        user = database.users.find_one({"_id": session["user_id"]}) if session else None
    except PyMongoError as exc:
        logger.error("Authentication lookup failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Authentication is temporarily unavailable. Check the SupportOps database connection.",
        ) from exc

    if user is None:
        raise HTTPException(status_code=401, detail="Your session has expired. Sign in again.")
    if user.get("is_active", True) is False:
        try:
            database.sessions.delete_one({"token_hash": token_hash})
        except PyMongoError as exc:
            logger.error("Inactive account session revocation failed (%s)", type(exc).__name__)
            raise HTTPException(status_code=503, detail="Authentication is temporarily unavailable.") from exc
        raise HTTPException(status_code=401, detail="This account is inactive. Contact an administrator.")
    return _public_user(user)


def require_agent(user: dict = Depends(get_current_user)) -> dict:
    if user.get("must_change_password"):
        raise HTTPException(status_code=403, detail="Change your temporary password before continuing.")
    if user["role"] != "agent":
        raise HTTPException(status_code=403, detail="This workspace is available to support agents only.")
    return user


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("must_change_password"):
        raise HTTPException(status_code=403, detail="Change your temporary password before continuing.")
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="The admin console is available to administrators only.")
    return user


def require_customer(user: dict = Depends(get_current_user)) -> dict:
    if user.get("must_change_password"):
        raise HTTPException(status_code=403, detail="Change your temporary password before continuing.")
    if user["role"] != "customer":
        raise HTTPException(status_code=403, detail="This portal is available to customers only.")
    return user


def _login_attempt_key(email: str) -> str:
    return hashlib.sha256(email.encode("utf-8")).hexdigest()


def _check_login_throttle(email: str) -> None:
    key = _login_attempt_key(email)
    now = datetime.now(timezone.utc)
    try:
        attempt = database.login_attempts.find_one({"key": key})
    except PyMongoError:
        return
    if not attempt:
        return
    locked_until = attempt.get("locked_until")
    if isinstance(locked_until, datetime):
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            raise HTTPException(
                status_code=429,
                detail="Too many failed sign-in attempts. Try again after 15 minutes.",
            )


def _record_failed_login(email: str) -> None:
    key = _login_attempt_key(email)
    now = datetime.now(timezone.utc)
    try:
        attempt = database.login_attempts.find_one({"key": key})
        count = int(attempt.get("failed_count", 0) if attempt else 0) + 1
        update = {
            "failed_count": count,
            "last_attempt_at": now,
            "locked_until": now + timedelta(minutes=15) if count >= 5 else None,
        }
        database.login_attempts.update_one(
            {"key": key},
            {"$set": update, "$setOnInsert": {"key": key}},
            upsert=True,
        )
    except PyMongoError:
        logger.warning("Failed-login throttle state could not be updated.")


def _clear_failed_login(email: str) -> None:
    try:
        database.login_attempts.delete_one({"key": _login_attempt_key(email)})
    except PyMongoError:
        logger.warning("Failed-login throttle state could not be cleared.")


@router.post("/register", status_code=201)
def register(request: RegisterRequest, response: Response) -> dict:
    full_name = request.full_name.strip()
    email = request.email.strip().lower()
    if len(full_name) < 2:
        raise HTTPException(status_code=422, detail="Enter your name.")
    if not EMAIL_PATTERN.fullmatch(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    user = {
        "full_name": full_name,
        "email": email,
        "password_hash": _hash_password(request.password),
        "role": "customer",
        "is_active": True,
        "created_at": datetime.now(timezone.utc),
    }
    try:
        if database.users.find_one({"email": email}, {"_id": 1}):
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        result = database.users.insert_one(user)
        user["_id"] = result.inserted_id
    except HTTPException:
        raise
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from exc
    except PyMongoError as exc:
        logger.error("Account registration failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Account registration is unavailable. Check the SupportOps database connection.",
        ) from exc

    _set_session(response, user)
    return {"user": _public_user(user)}


@router.post("/login")
def login(request: LoginRequest, response: Response) -> dict:
    email = request.email.strip().lower()
    if not EMAIL_PATTERN.fullmatch(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")

    _check_login_throttle(email)

    try:
        user = database.users.find_one({"email": email})
    except PyMongoError as exc:
        logger.error("Account lookup failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Sign-in is temporarily unavailable. Check the SupportOps database connection.",
        ) from exc

    if (
        user is None
        or user.get("role") != request.role
        or user.get("is_active", True) is False
        or not _verify_password(request.password, user.get("password_hash", ""))
    ):
        _record_failed_login(email)
        raise HTTPException(status_code=401, detail="Email, password, or account type is incorrect.")

    _clear_failed_login(email)
    _set_session(response, user)
    return {"user": _public_user(user)}


@router.get("/me")
def read_current_user(user: dict = Depends(get_current_user)) -> dict:
    return {"user": user}


@router.patch("/profile")
def update_profile(
    request: ProfileRequest,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    full_name = request.full_name.strip()
    email = request.email.strip().lower()
    if len(full_name) < 2:
        raise HTTPException(status_code=422, detail="Enter your name.")
    if not EMAIL_PATTERN.fullmatch(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    try:
        duplicate = database.users.find_one(
            {"email": email, "_id": {"$ne": ObjectId(current_user["id"])}},
            {"_id": 1},
        )
        if duplicate:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        database.users.update_one(
            {"_id": ObjectId(current_user["id"])},
            {"$set": {"full_name": full_name, "email": email, "updated_at": datetime.now(timezone.utc)}},
        )
        user = database.users.find_one({"_id": ObjectId(current_user["id"])})
    except HTTPException:
        raise
    except PyMongoError as exc:
        logger.error("Profile update failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Profile could not be updated.") from exc
    if user is None:
        raise HTTPException(status_code=401, detail="Your session has expired. Sign in again.")
    return {"user": _public_user(user)}


@router.post("/password/change")
def change_password(
    request: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user),
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    try:
        user_id = ObjectId(current_user["id"])
        stored_user = database.users.find_one({"_id": user_id})
        if stored_user is None or not _verify_password(
            request.current_password,
            stored_user.get("password_hash", ""),
        ):
            raise HTTPException(status_code=400, detail="The current password is incorrect.")
        database.users.update_one(
            {"_id": user_id},
            {
                "$set": {
                    "password_hash": _hash_password(request.new_password),
                    "must_change_password": False,
                    "updated_at": datetime.now(timezone.utc),
                }
            },
        )
        if session_token:
            token_hash = hashlib.sha256(session_token.encode("utf-8")).hexdigest()
            database.sessions.delete_many({"user_id": user_id, "token_hash": {"$ne": token_hash}})
        updated_user = {**stored_user, "must_change_password": False}
    except HTTPException:
        raise
    except PyMongoError as exc:
        logger.error("Password update failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Password could not be changed.") from exc
    return {"user": _public_user(updated_user), "status": "changed"}


def _send_password_reset_email(email: str, token: str) -> None:
    if not settings.smtp_host or not settings.smtp_sender:
        raise RuntimeError("SMTP_HOST and SMTP_SENDER must be configured for password recovery.")
    message = EmailMessage()
    message["Subject"] = "Reset your SupportOps password"
    message["From"] = settings.smtp_sender
    message["To"] = email
    reset_url = f"{settings.frontend_url.rstrip('/')}/reset-password?token={token}"
    message.set_content(
        "A password reset was requested for your SupportOps account.\n\n"
        f"Use this link within 60 minutes: {reset_url}\n\n"
        "If you did not request this, you can ignore this message."
    )
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)


@router.post("/password/reset-request")
def request_password_reset(request: PasswordResetRequest) -> dict[str, str]:
    email = request.email.strip().lower()
    if not EMAIL_PATTERN.fullmatch(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    try:
        user = database.users.find_one({"email": email, "is_active": {"$ne": False}})
        if user is not None:
            token = secrets.token_urlsafe(32)
            now = datetime.now(timezone.utc)
            database.password_reset_tokens.insert_one(
                {
                    "user_id": user["_id"],
                    "token_hash": hashlib.sha256(token.encode("ascii")).hexdigest(),
                    "created_at": now,
                    "expires_at": now + timedelta(hours=1),
                }
            )
            try:
                _send_password_reset_email(email, token)
            except (OSError, smtplib.SMTPException, RuntimeError) as exc:
                database.password_reset_tokens.delete_one(
                    {"token_hash": hashlib.sha256(token.encode("ascii")).hexdigest()}
                )
                logger.error("Password reset email could not be sent (%s)", type(exc).__name__)
    except PyMongoError as exc:
        logger.error("Password reset request failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Password recovery is temporarily unavailable.") from exc
    return {"message": "If an active account uses that email, password reset instructions will be sent."}


@router.post("/password/reset")
def reset_password(request: PasswordResetConfirmRequest) -> dict[str, str]:
    token_hash = hashlib.sha256(request.token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    try:
        reset = database.password_reset_tokens.find_one(
            {"token_hash": token_hash, "expires_at": {"$gt": now}}
        )
        if reset is None:
            raise HTTPException(status_code=400, detail="This password reset link is invalid or expired.")
        result = database.users.update_one(
            {"_id": reset["user_id"], "is_active": {"$ne": False}},
            {
                "$set": {
                    "password_hash": _hash_password(request.new_password),
                    "must_change_password": False,
                    "updated_at": now,
                }
            },
        )
        if not result.matched_count:
            raise HTTPException(status_code=400, detail="This password reset link is invalid or expired.")
        database.sessions.delete_many({"user_id": reset["user_id"]})
        database.password_reset_tokens.delete_many({"user_id": reset["user_id"]})
    except HTTPException:
        raise
    except PyMongoError as exc:
        logger.error("Password reset failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Password could not be reset.") from exc
    return {"status": "reset"}


@router.post("/logout")
def logout(
    response: Response,
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, str]:
    if session_token:
        token_hash = hashlib.sha256(session_token.encode("utf-8")).hexdigest()
        try:
            database.sessions.delete_one({"token_hash": token_hash})
        except PyMongoError as exc:
            logger.error("Session revocation failed (%s)", type(exc).__name__)
            raise HTTPException(
                status_code=503,
                detail="Sign-out is temporarily unavailable. Check the SupportOps database connection.",
            ) from exc
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api",
    )
    return {"status": "signed_out"}
