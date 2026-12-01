from typing import Any

from app.database import database

STATUSES = ("Open", "In Progress", "Waiting for Customer", "Resolved", "Closed")
PRIORITIES = ("Critical", "High", "Medium", "Low")
CATEGORIES = (
    "Technical Support",
    "Billing and Payments",
    "Account and Login",
    "Orders and Delivery",
    "Refunds and Returns",
    "Subscription Management",
    "Product Issues",
    "General Enquiries",
)


def get_active_categories(database_instance: Any = database) -> list[str]:
    system_settings = getattr(database_instance, "system_settings", None)
    if system_settings is None:
        return list(CATEGORIES)
    saved = system_settings.find_one({"key": "categories"})
    if saved is None:
        return list(CATEGORIES)
    values = saved.get("value")
    if not isinstance(values, list):
        raise ValueError("Stored category settings have an invalid format.")
    configured = {}
    for item in values:
        if not isinstance(item, dict) or item.get("name") not in CATEGORIES or not isinstance(item.get("is_active"), bool):
            raise ValueError("Stored category settings contain an invalid category.")
        configured[item["name"]] = item["is_active"]
    return [name for name in CATEGORIES if configured.get(name, False)]
