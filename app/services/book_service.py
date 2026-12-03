from sqlalchemy.orm import Session, selectinload

from app.models.book import Book, BookCopy
from app.models.review import Review


from sqlalchemy import func, or_


def get_all_books(
    db: Session,
    genre: str | None = None,
    tags: list[str] | None = None,
    available: bool | None = None,
    min_year: int | None = None,
    min_rating: float | None = None,
    search: str | None = None,
    sort: str | None = None,
    tag_mode: str = "all"
):
    copy_counts = (
        db.query(
            BookCopy.book_id,
            func.count(BookCopy.id).label("available_count")
        )
        .filter(BookCopy.status == "available")
        .group_by(BookCopy.book_id)
        .all()
    )

    counts = {
        book_id: available_count
        for book_id, available_count in copy_counts
    }

    rating_rows = (
        db.query(
            Review.book_id,
            func.avg(Review.rating).label(
                "average_rating"
            ),
            func.count(Review.id).label(
                "review_count"
            )
        )
        .group_by(
            Review.book_id
        )
        .all()
    )

    ratings = {
        book_id: {
            "averageRating": round(
                float(average_rating),
                1
            ),
            "reviewCount": review_count
        }
        for (
            book_id,
            average_rating,
            review_count
        ) in rating_rows
    }

    query = (
        db.query(Book)
        .options(
            selectinload(Book.tags)
        )
    )

    if search is not None:
        search_text = f"%{search}%"

        query = query.filter(
            Book.title.ilike(search_text)
            | Book.author.ilike(search_text)
            | Book.description.ilike(search_text)
        )

    if genre is not None:
        query = query.filter(
            Book.genre == genre
        )

    if min_year is not None:
        query = query.filter(
            Book.publication_year >= min_year
        )

    if tags:
        if tag_mode == "any":
            query = query.filter(or_(*(Book.tags.any(name=tag) for tag in tags)))
        else:
            for tag in tags:
                query = query.filter(Book.tags.any(name=tag))

    books = query.all()
    
    result = []

    for book in books:
        available_count = counts.get(
            book.id,
            0
        )

        rating_info = ratings.get(
            book.id,
            {
                "averageRating": None,
                "reviewCount": 0
            }
        )

        if (
            available is True
            and available_count == 0
        ):
            continue

        if (
            available is False
            and available_count > 0
        ):
            continue

        if min_rating is not None:
            if rating_info["averageRating"] is None:
                continue

            if (
                rating_info["averageRating"]
                < min_rating
            ):
                continue

        result.append({
            "id": book.id,
            "title": book.title,
            "author": book.author,
            "genre": book.genre,
            "publicationYear": book.publication_year,
            "description": book.description,
            "tags": [
                tag.name
                for tag in book.tags
            ],
            "averageRating": (
                rating_info["averageRating"]
            ),
            "reviewCount": (
                rating_info["reviewCount"]
            ),
            "availableCopies": available_count
            
            
        })

    if sort == "rating_desc":
        result.sort(
            key=lambda book: (
                book["averageRating"]
                if book["averageRating"] is not None
                else -1
            ),
            reverse=True
        )

    elif sort == "year_desc":
        result.sort(
            key=lambda book: book["publicationYear"],
            reverse=True
        )

    elif sort == "year_asc":
        result.sort(
            key=lambda book: book["publicationYear"]
        )

    elif sort == "title_asc":
        result.sort(
            key=lambda book: book["title"].lower()
        )

    elif sort == "title_desc":
        result.sort(key=lambda book: book["title"].lower(), reverse=True)

    elif sort == "availability_desc":
        result.sort(
            key=lambda book: book["availableCopies"],
            reverse=True
        )
        
    return result


def get_book_by_id(db: Session, book_id: int):
    book = (
        db.query(Book)
        .options(
            selectinload(Book.tags)
        )
        .filter(Book.id == book_id)
        .first()
    )

    if book is None:
        return None

    available_copies = (
        db.query(BookCopy)
        .filter(
            BookCopy.book_id == book.id,
            BookCopy.status == "available"
        )
        .count()
    )

    average_rating, review_count = (
        db.query(func.avg(Review.rating), func.count(Review.id))
        .filter(Review.book_id == book.id)
        .one()
    )

    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "genre": book.genre,
        "publicationYear": book.publication_year,
        "description": book.description,
        "tags": [
            tag.name
            for tag in book.tags
        ],
        "availableCopies": available_copies,
        "averageRating": round(float(average_rating), 1) if average_rating is not None else None,
        "reviewCount": review_count
    }