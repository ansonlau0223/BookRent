"""Scope checks for the user-facing website assistant."""
import re
from urllib.parse import urlsplit

from app.schemas.ai_search import AIResponse


SCOPE_MESSAGE = "I can help with user-facing BookRent functions."
USER_PAGES = {"/", "/index.html", "/login.html", "/register.html", "/book.html", "/profile.html"}


def is_admin_request(message: str) -> bool:
    text = message.lower().replace("’", "'")
    admin = re.search(r"\badmin(?:s|istrator|istrators|istration|istrative)?\b", text)
    other_user = re.search(r"\b(?:another|other|someone else(?:'s)?|somebody else(?:'s)?)\b", text)
    cancel = re.search(r"\bcancel(?:led|ing)?\b", text)
    rental = re.search(r"\b(?:rental|rentals|reservation|reservations)\b", text)
    catalog_management = re.search(r"\b(?:manage books|add a book|add another copy)\b", text)
    return bool(admin or (cancel and other_user and rental) or catalog_management)


def scope_response() -> AIResponse:
    return AIResponse(intent="HELP", message=SCOPE_MESSAGE)


def is_user_page(page: str) -> bool:
    try:
        url = urlsplit(page.strip())
        return not (url.scheme or url.netloc) and url.path in USER_PAGES
    except ValueError:
        return False


def safe_assistant_result(result: dict) -> dict:
    page = result.get("page")
    target = result.get("target")
    invalid_page = page is not None and (
        not isinstance(page, str) or not is_user_page(page)
    )
    invalid_target = target is not None and (
        not isinstance(target, str) or target.strip().lower().startswith("admin")
    )
    if invalid_page or invalid_target or is_admin_request(result.get("message") or ""):
        return {"intent": "HELP", "message": SCOPE_MESSAGE, "page": None,
                "target": None, "filters": None, "books": []}
    return result
