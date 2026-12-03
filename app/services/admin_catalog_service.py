from collections import Counter
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.book import Book, BookCopy
from app.models.tag import Tag
from app.schemas.admin_book import AdminBookCreate, AdminBookUpdate
from app.services.reservation_service import lock_book


def resolve_tags(db: Session, names: list[str]):
    tags = []
    # New names use a canonical form; existing spellings are reused.
    normalized = sorted({name.strip().lower() for name in names if name.strip()})
    for name in normalized:
        tag = (db.query(Tag).filter(func.lower(func.trim(Tag.name)) == name)
               .order_by(Tag.id).first())
        if tag is None:
            try:
                with db.begin_nested():
                    tag = Tag(name=name)
                    db.add(tag)
                    db.flush()
            except IntegrityError:
                tag = db.query(Tag).filter(Tag.name == name).one()
        tags.append(tag)
    return tags


def list_catalog(db: Session, include_retired: bool = False):
    books = (db.query(Book).options(selectinload(Book.tags), selectinload(Book.copies))
             .order_by(Book.id).all())
    result = []
    for book in books:
        counts = Counter(copy.status for copy in book.copies)
        result.append({
            "id": book.id, "title": book.title, "author": book.author,
            "genre": book.genre, "publicationYear": book.publication_year,
            "description": book.description, "tags": sorted(tag.name for tag in book.tags),
            "totalCopies": sum(counts[status] for status in ("available", "rented", "reserved")),
            "availableCopies": counts["available"], "rentedCopies": counts["rented"],
            "reservedCopies": counts["reserved"],
            "copies": [{"bookCopyId": copy.id, "status": copy.status}
                       for copy in sorted(book.copies, key=lambda item: item.id)
                       if include_retired or copy.status != "retired"]
        })
    return result


def create_book(db: Session, data: AdminBookCreate):
    try:
        book = Book(title=data.title, author=data.author, genre=data.genre,
                    publication_year=data.publicationYear, description=data.description)
        db.add(book)
        db.flush()
        book.tags = resolve_tags(db, data.tags)
        db.commit()
        return {"id": book.id}
    except Exception:
        db.rollback()
        raise


def update_book(db: Session, book_id: int, data: AdminBookUpdate):
    try:
        book = lock_book(db, book_id)
        fields = data.model_dump(exclude_unset=True)
        for key in ("title", "author", "genre", "description"):
            if key in fields:
                setattr(book, key, fields[key])
        if "publicationYear" in fields:
            book.publication_year = fields["publicationYear"]
        if "tags" in fields:
            book.tags = resolve_tags(db, fields["tags"])
        db.commit()
        return {"id": book.id}
    except Exception:
        db.rollback()
        raise


def add_copy(db: Session, book_id: int):
    try:
        lock_book(db, book_id)
        copy = BookCopy(id=f"BOOK-{book_id}-{uuid4().hex}", book_id=book_id, status="available")
        db.add(copy)
        db.commit()
        return {"bookCopyId": copy.id, "bookId": copy.book_id, "status": copy.status}
    except Exception:
        db.rollback()
        raise


def retire_copy(db: Session, copy_id: str):
    try:
        book_id = db.query(BookCopy.book_id).filter(BookCopy.id == copy_id).scalar()
        if book_id is None:
            raise HTTPException(status_code=404, detail="Book copy not found")
        lock_book(db, book_id)
        copy = db.query(BookCopy).filter(BookCopy.id == copy_id).with_for_update().first()
        if copy is None:
            raise HTTPException(status_code=404, detail="Book copy not found")
        if copy.status != "available":
            raise HTTPException(status_code=409, detail="Only available copies can be retired")
        copy.status = "retired"
        db.commit()
        return {"bookCopyId": copy.id, "bookId": copy.book_id, "status": copy.status}
    except Exception:
        db.rollback()
        raise
