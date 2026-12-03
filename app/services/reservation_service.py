from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.email_outbox import EmailOutbox
from app.models.user import User
from app.models.book import Book, BookCopy
from app.models.reservation import Reservation


def lock_book(db: Session, book_id: int):
    # All lifecycle operations take this lock first, before rental, reservation,
    # or copy locks, so transitions for a book cannot race or deadlock.
    book = db.query(Book).filter(Book.id == book_id).with_for_update().first()
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")
    return book


def promote_waiting_reservation(db: Session, book: Book, copy: BookCopy):
    reservation = (
        db.query(Reservation)
        .filter(Reservation.book_id == book.id, Reservation.status == "waiting")
        .order_by(Reservation.id.asc())
        .with_for_update()
        .first()
    )
    if reservation is None:
        copy.status = "available"
        return None

    reservation.status = "ready"
    reservation.book_copy_id = copy.id
    copy.status = "reserved"
    user = db.query(User).filter(User.id == reservation.user_id).first()
    db.add(EmailOutbox(
        recipient=user.email,
        subject="Your reserved book is ready",
        body=(
            f"{book.title} is now available for your reservation. "
            "Please log in to BookRent to rent the book."
        ),
        status="pending",
        retry_count=0
    ))
    return reservation


def create_reservation(db: Session, user_id: int, book_id: int):
    book = lock_book(db, book_id)
    existing = (
        db.query(Reservation)
        .filter(
            Reservation.user_id == user_id,
            Reservation.book_id == book_id,
            Reservation.status.in_(["waiting", "ready"])
        )
        .with_for_update()
        .first()
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="Active reservation already exists")

    available = (
        db.query(BookCopy)
        .filter(BookCopy.book_id == book_id, BookCopy.status == "available")
        .with_for_update()
        .first()
    )
    if available is not None:
        raise HTTPException(status_code=409, detail="A copy is currently available; rent it instead")

    reservation = Reservation(user_id=user_id, book_id=book_id, status="waiting")
    user = db.query(User).filter(User.id == user_id).first()
    db.add(reservation)
    db.add(EmailOutbox(
        recipient=user.email,
        subject="BookRent reservation confirmation",
        body=(f"Your reservation for {book.title} has been created successfully. "
              "BookRent will notify you when a copy becomes available."),
        status="pending", retry_count=0
    ))
    db.flush()
    position = db.query(Reservation).filter(
        Reservation.book_id == book_id,
        Reservation.status == "waiting",
        Reservation.id < reservation.id
    ).count() + 1
    db.commit()
    return {
        "reservationId": reservation.id, "bookId": reservation.book_id,
        "status": reservation.status, "queuePosition": position,
        "bookCopyId": reservation.book_copy_id
    }


def cancel_reservation(db: Session, user_id: int, reservation_id: int, admin: bool = False):
    book_id = db.query(Reservation.book_id).filter(Reservation.id == reservation_id).scalar()
    if book_id is None:
        raise HTTPException(status_code=404, detail="Reservation not found")
    book = lock_book(db, book_id)
    reservation = (
        db.query(Reservation).filter(Reservation.id == reservation_id)
        .with_for_update().first()
    )
    if reservation is None:
        raise HTTPException(status_code=404, detail="Reservation not found")
    if not admin and reservation.user_id != user_id:
        raise HTTPException(status_code=403, detail="You cannot cancel another user's reservation")
    if reservation.status not in ("waiting", "ready"):
        raise HTTPException(status_code=409, detail="Reservation is not active")

    copy = None
    if reservation.status == "ready":
        copy = (
            db.query(BookCopy)
            .filter(BookCopy.id == reservation.book_copy_id, BookCopy.book_id == book_id)
            .with_for_update().first()
        )
        if copy is None or copy.status != "reserved":
            raise HTTPException(status_code=409, detail="Reserved copy is unavailable")

    reservation.status = "cancelled_by_admin" if admin else "cancelled"
    reservation.book_copy_id = None
    if copy is not None:
        promote_waiting_reservation(db, book, copy)

    if admin:
        user = db.query(User).filter(User.id == reservation.user_id).first()
        db.add(EmailOutbox(
            recipient=user.email, subject="BookRent reservation cancelled",
            body=(f"Your reservation for {book.title} was cancelled by the BookRent administrator. "
                  f"Reservation ID: {reservation.id}."),
            status="pending", retry_count=0
        ))
    db.commit()
    return reservation

def get_user_reservations(
    db: Session,
    user_id: int
):
    reservations = (
        db.query(Reservation)
        .filter(
            Reservation.user_id
            == user_id
        )
        .order_by(
            Reservation.id.desc()
        )
        .all()
    )

    result = []

    for reservation in reservations:
        queue_position = None

        if reservation.status == "waiting":
            earlier_waiting = (
                db.query(Reservation)
                .filter(
                    Reservation.book_id
                    == reservation.book_id,
                    Reservation.status
                    == "waiting",
                    Reservation.id
                    < reservation.id
                )
                .count()
            )

            queue_position = (
                earlier_waiting + 1
            )

        elif reservation.status == "ready":
            queue_position = 1

        result.append({
            "reservationId":
                reservation.id,

            "bookId":
                reservation.book_id,

            "status":
                reservation.status,

            "queuePosition":
                queue_position,

            "bookCopyId":
                reservation.book_copy_id,

            "createdAt":
                reservation.created_at
        })

    return result