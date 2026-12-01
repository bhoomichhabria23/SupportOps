from pymongo.errors import PyMongoError

from app.database import initialize_indexes


def main() -> None:
    try:
        initialize_indexes()
    except PyMongoError as exc:
        raise SystemExit(
            f"Could not initialize SupportOps MongoDB indexes ({type(exc).__name__}). "
            "Check MONGODB_URI in the root .env file and confirm the database is reachable."
        ) from exc
    print("MongoDB is reachable and SupportOps indexes are ready.")


if __name__ == "__main__":
    main()
