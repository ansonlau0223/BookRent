from sqlalchemy.orm import Session

from app.ai.rule_based_provider import RuleBasedProvider
from app.models.book import Book, BookCopy
from app.services.book_service import get_all_books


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

            if not logged_in:
                return {
                    "intent": "WEBSITE_GUIDANCE",
                    "message": (
                        "You need to log in before "
                        "renting a book. Use the Login "
                        "button near the top of the page."
                    ),
                    "target": "login",
                    "filters": None,
                    "books": []
                }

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

            if available_copy is None:
                reserve_target = (
                    f"catalog-reserve-book-"
                    f"{mentioned_book.id}"
                )

                return {
                    "intent": "WEBSITE_GUIDANCE",
                    "message": (
                        f"{mentioned_book.title} "
                        "currently has no available copies. "
                        "Use Reserve instead."
                    ),
                    "target": reserve_target,
                    "filters": None,
                    "books": []
                }

            rent_target = (
                f"catalog-rent-book-"
                f"{mentioned_book.id}"
            )

            if rent_target not in visible_targets:
                return {
                    "intent": "HELP",
                    "message": (
                        f"{mentioned_book.title} is available, "
                        "but its Rent button is not currently "
                        "visible. Find the book in the Books "
                        "section first."
                    ),
                    "target": "refresh-books",
                    "filters": None,
                    "books": []
                }

            return {
                "intent": "WEBSITE_GUIDANCE",
                "message": (
                    f"{mentioned_book.title} "
                    "is currently available. "
                    "Click the highlighted Rent button."
                ),
                "target": rent_target,
                "filters": None,
                "books": []
            }

        if "reserve" in message_lower:

            if not logged_in:
                return {
                    "intent": "WEBSITE_GUIDANCE",
                    "message": (
                        "You need to log in before "
                        "reserving a book. Use the Login "
                        "button near the top of the page."
                    ),
                    "target": "login",
                    "filters": None,
                    "books": []
                }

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
                rent_target = (
                    f"catalog-rent-book-"
                    f"{mentioned_book.id}"
                )

                return {
                    "intent": "WEBSITE_GUIDANCE",
                    "message": (
                        f"{mentioned_book.title} "
                        "currently has an available copy. "
                        "You should rent it instead."
                    ),
                    "target": rent_target,
                    "filters": None,
                    "books": []
                }

            reserve_target = (
                f"catalog-reserve-book-"
                f"{mentioned_book.id}"
            )

            return {
                "intent": "WEBSITE_GUIDANCE",
                "message": (
                    f"{mentioned_book.title} "
                    "is currently unavailable. "
                    "Click the highlighted Reserve button."
                ),
                "target": reserve_target,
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