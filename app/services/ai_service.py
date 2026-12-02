from sqlalchemy.orm import Session

from app.ai.rule_based_provider import RuleBasedProvider
from app.services.book_service import get_all_books
from app.models.book import Book
from app.models.book import Book, BookCopy

provider = RuleBasedProvider()

def find_book_in_message(
    db: Session,
    message: str
):
    books = db.query(Book).all()

    message_lower = message.lower()

    for book in books:
        if book.title.lower() in message_lower:
            return book

    return None

def handle_ai_message(
    db: Session,
    message: str,
    page_context=None
):
    logged_in = False
    visible_targets = []

    if page_context is not None:
        logged_in = page_context.loggedIn
        visible_targets = page_context.visibleTargets
    message_lower = message.lower()

    mentioned_book = find_book_in_message(
        db,
        message
    )

    if mentioned_book is not None:

        if "rent" in message_lower:

            available_copy = (
                db.query(BookCopy)
                .filter(
                    BookCopy.book_id
                    == mentioned_book.id,
                    BookCopy.status
                    == "available"
                )
                .first()
            )

            if available_copy is not None:
                return {
                    "intent": "WEBSITE_GUIDANCE",
                    "message": (
                        f"{mentioned_book.title} "
                        "is currently available. "
                        "Click the Rent button."
                    ),
                    "target": (
                        f"catalog-rent-book-{mentioned_book.id}"
                    ),
                    "filters": None,
                    "books": []
                }

            return {
                "intent": "WEBSITE_GUIDANCE",
                "message": (
                    f"{mentioned_book.title} "
                    "currently has no available copies. "
                    "Use Reserve instead."
                ),
                "target": (
                    f"catalog-reserve-book-{mentioned_book.id}"
                ),
                "filters": None,
                "books": []
            }
        
    ai_response = provider.handle_message(
        message
    )

    books = []

    if (
        ai_response.intent == "SEARCH"
        or ai_response.intent == "RECOMMENDATION"
    ):
        filters = ai_response.filters

        if filters is not None:
            books = get_all_books(
                db=db,
                genre=filters.genre,
                tags=filters.tags,
                available=filters.available,
                min_year=filters.minYear,
                min_rating=filters.minRating,
                search=filters.search,
                sort=filters.sort
            )

    return {
        "intent": ai_response.intent,
        "message": ai_response.message,
        "target": ai_response.target,
        "filters": (
            ai_response.filters.model_dump()
            if ai_response.filters is not None
            else None
        ),
        "books": books
    }