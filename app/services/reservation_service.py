from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.email_outbox import EmailOutbox
from app.models.user import User
from app.models.book import Book, BookCopy
from app.models.reservation import Reservation


def create_reservation(
    db: Session,
    user_id: int,
    book_id: int
):
    book = (
        db.query(Book)
        .filter(Book.id == book_id)
        .first()
    )

    if book is None:
        raise HTTPException(
            status_code=404,
            detail="Book not found"
        )

    available_copy = (
        db.query(BookCopy)
        .filter(
            BookCopy.book_id == book_id,
            BookCopy.status == "available"
        )
        .first()
    )

    if available_copy is not None:
        raise HTTPException(
            status_code=409,
            detail="A copy is currently available; rent it instead"
        )

    existing_reservation = (
        db.query(Reservation)
        .filter(
            Reservation.user_id == user_id,
            Reservation.book_id == book_id,
            Reservation.status == "waiting"
        )
        .first()
    )

    if existing_reservation is not None:
        return {
            "reservationId": existing_reservation.id,
            "bookId": existing_reservation.book_id,
            "status": existing_reservation.status
        }

    reservation = Reservation(
        user_id=user_id,
        book_id=book_id,
        status="waiting"
    )

    user = (
        db.query(User)
        .filter(
            User.id == user_id
        )
        .first()
    )

    email_job = EmailOutbox(
        recipient=user.email,
        subject="BookRent reservation confirmation",
        body=(
            f"Your reservation for {book.title} "
            "has been created successfully. "
            "BookRent will notify you when "
            "a copy becomes available."
        ),
        status="pending",
        retry_count=0
    )

    db.add(reservation)
    db.add(email_job)
    db.commit()
    db.refresh(reservation)

    earlier_waiting = (
        db.query(Reservation)
        .filter(
            Reservation.book_id == book_id,
            Reservation.status == "waiting",
            Reservation.id < reservation.id
        )
        .count()
    )

    queue_position = (
        earlier_waiting + 1
    )

    return {
        "reservationId":
            reservation.id,

        "bookId":
            reservation.book_id,

        "status":
            reservation.status,

        "queuePosition":
            queue_position
    }

def cancel_reservation(
    db: Session,
    user_id: int,
    reservation_id: int
):
    reservation = (
        db.query(Reservation)
        .filter(
            Reservation.id == reservation_id
        )
        .first()
    )

    if reservation is None:
        raise HTTPException(
            status_code=404,
            detail="Reservation not found"
        )

    if reservation.user_id != user_id:
        raise HTTPException(
            status_code=403,
            detail="You cannot cancel another user's reservation"
        )

    reservation.status = "cancelled"

    db.commit()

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
                queue_position
        })

    return result