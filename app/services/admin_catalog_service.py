from collections import Counter
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.book import Book, BookCopy
from app.models.tag import Tag, book_tags
from app.models.rental import Rental
from app.models.reservation import Reservation
from app.models.review import Review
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


def delete_book(db: Session, book_id: int):
    try:
        book = lock_book(db, book_id)
        copies = db.query(BookCopy).filter(BookCopy.book_id == book_id).with_for_update().all()
        copy_ids = [copy.id for copy in copies]
        history = (
            db.query(Rental.id).filter(or_(Rental.book_id == book_id, Rental.book_copy_id.in_(copy_ids))).first()
            or db.query(Reservation.id).filter(or_(Reservation.book_id == book_id, Reservation.book_copy_id.in_(copy_ids))).first()
            or db.query(Review.id).filter(Review.book_id == book_id).first()
        )
        if history:
            raise HTTPException(status_code=409, detail="Book cannot be deleted because historical records reference it.")
        if any(copy.status not in ("available", "retired") for copy in copies):
            raise HTTPException(status_code=409, detail="Book cannot be deleted while copies are rented or reserved.")
        db.execute(delete(book_tags).where(book_tags.c.book_id == book_id))
        for copy in copies:
            db.delete(copy)
        db.flush()
        db.delete(book)
        db.commit()
        return {"id": book_id, "deleted": True}
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Book cannot be deleted because related records reference it.")
    except Exception:
        db.rollback()
        raise


def list_tag_details(db: Session):
    return [{"id": tag_id, "name": name, "bookCount": count} for tag_id, name, count in (
        db.query(Tag.id, Tag.name, func.count(book_tags.c.book_id))
        .outerjoin(book_tags, Tag.id == book_tags.c.tag_id)
        .group_by(Tag.id, Tag.name).order_by(func.lower(Tag.name), Tag.id).all()
    )]


def delete_tag(db: Session, tag_id: int):
    try:
        tag = db.query(Tag).filter(Tag.id == tag_id).with_for_update().first()
        if tag is None:
            raise HTTPException(status_code=404, detail="Tag not found")
        db.execute(delete(book_tags).where(book_tags.c.tag_id == tag_id))
        db.delete(tag)
        db.commit()
        return {"id": tag_id, "deleted": True}
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Tag is in use; please retry.")
    except Exception:
        db.rollback()
        raise
