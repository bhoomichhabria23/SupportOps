import argparse
import base64
import getpass
import hashlib
import secrets

from pymongo.errors import DuplicateKeyError, PyMongoError

from app.database import database, initialize_indexes


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        310_000,
    )
    return "$".join(
        (
            "pbkdf2_sha256",
            "310000",
            base64.urlsafe_b64encode(salt).decode("ascii"),
            base64.urlsafe_b64encode(digest).decode("ascii"),
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the first SupportOps administrator.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()

    password = getpass.getpass("New administrator password: ")
    confirm = getpass.getpass("Confirm administrator password: ")
    if password != confirm:
        raise SystemExit("Passwords do not match.")
    if len(password) < 10:
        raise SystemExit("The administrator password must contain at least 10 characters.")

    try:
        initialize_indexes()
    except PyMongoError as exc:
        raise SystemExit(f"MongoDB indexes could not be initialized: {type(exc).__name__}") from exc

    record = {
        "full_name": args.name.strip(),
        "email": args.email.strip().lower(),
        "password_hash": hash_password(password),
        "role": "admin",
        "is_active": True,
    }
    try:
        if database.users.find_one({"email": record["email"]}):
            raise SystemExit("An account already exists with that email.")
        result = database.users.insert_one(record)
    except DuplicateKeyError:
        raise SystemExit("An account already exists with that email.")
    except PyMongoError as exc:
        raise SystemExit(f"Administrator could not be created: {type(exc).__name__}") from exc

    print(f"Administrator created: {result.inserted_id}")


if __name__ == "__main__":
    main()
