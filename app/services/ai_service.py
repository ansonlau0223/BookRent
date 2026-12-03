from sqlalchemy.orm import Session

from app.ai.rule_based_provider import RuleBasedProvider
from app.models.book import Book, BookCopy
from app.models.tag import Tag
from app.services.book_service import get_all_books
from app.ai.openrouter_provider import OpenRouterProvider


primary_provider = OpenRouterProvider()
fallback_provider = RuleBasedProvider()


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

def choose_visible_target(
    visible_targets: list[str],
    assistant_target: str,
    catalog_target: str
):
    if assistant_target in visible_targets:
        return assistant_target

    if catalog_target in visible_targets:
        return catalog_target

    return None

def get_ai_catalog_context(
    db: Session
):
    genres = (
        db.query(Book.genre)
        .distinct()
        .all()
    )

    tags = (
        db.query(Tag.name)
        .order_by(Tag.name)
        .all()
    )

    books = (
        db.query(Book)
        .all()
    )

    return {
        "genres": [
            genre
            for (genre,) in genres
        ],
        "tags": [
            tag
            for (tag,) in tags
        ],
        "books": [
            {
                "id": book.id,
                "title": book.title,
                "author": book.author,
                "genre": book.genre,
                "publicationYear":
                    book.publication_year
            }
            for book in books
        ]
    }

def handle_ai_message(
    db: Session,
    message: str,
    page_context=None
):
    logged_in = False
    visible_targets = []
    catalog_context = get_ai_catalog_context(
        db
    )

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
                        "form on the Login page."
                    ),
                    "page": "/login.html",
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
                    "page": None,
                    "target": reserve_target,
                    "filters": None,
                    "books": []
                }

            rent_target = choose_visible_target(
                visible_targets=visible_targets,
                assistant_target=(
                    f"assistant-rent-book-"
                    f"{mentioned_book.id}"
                ),
                catalog_target=(
                    f"catalog-rent-book-"
                    f"{mentioned_book.id}"
                )
            )

            if rent_target is None:
                return {
                    "intent": "HELP",
                    "message": (
                        f"{mentioned_book.title} is available, "
                        "but its Rent button is not currently "
                        "visible. Find the book in the Books "
                        "section first."
                    ),
                    "page": None,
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
                "page": None,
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
                        "form on the Login page."
                    ),
                    "page": "/login.html",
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
                rent_target = choose_visible_target(
                    visible_targets=visible_targets,
                    assistant_target=(
                        f"assistant-rent-book-"
                        f"{mentioned_book.id}"
                    ),
                    catalog_target=(
                        f"catalog-rent-book-"
                        f"{mentioned_book.id}"
                    )
                )

                return {
                    "intent": "WEBSITE_GUIDANCE",
                    "message": (
                        f"{mentioned_book.title} "
                        "currently has an available copy. "
                        "You should rent it instead."
                    ),
                    "page": None,
                    "target": rent_target,
                    "filters": None,
                    "books": []
                }

            reserve_target = choose_visible_target(
                visible_targets=visible_targets,
                assistant_target=(
                    f"assistant-reserve-book-"
                    f"{mentioned_book.id}"
                ),
                catalog_target=(
                    f"catalog-reserve-book-"
                    f"{mentioned_book.id}"
                )
            )

            if reserve_target is None:
                return {
                    "intent": "HELP",
                    "message": (
                        f"{mentioned_book.title} "
                        "currently has no available copies. "
                        "Find the book in the Books section "
                        "and use Reserve."
                    ),
                    "page": None,
                    "target": "refresh-books",
                    "filters": None,
                    "books": []
                }
            return {
                "intent": "WEBSITE_GUIDANCE",
                "message": (
                    f"{mentioned_book.title} "
                    "currently has no available copies. "
                    "Click the highlighted Reserve button."
                ),
                "page": None,
                "target": reserve_target,
                "filters": None,
                "books": []
            }

    try:
        ai_response = primary_provider.handle_message(
            message,
            page_context=page_context,
            catalog_context=catalog_context
        )

    except Exception:
        ai_response = fallback_provider.handle_message(
            message,
            page_context=page_context,
            catalog_context=catalog_context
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
        "page": ai_response.page,
        "target": ai_response.target,
        "filters": (
            ai_response.filters.model_dump()
            if ai_response.filters is not None
            else None
        ),
        "books": books
    }