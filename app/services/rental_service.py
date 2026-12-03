from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session
import hashlib
from app.models.book import Book, BookCopy
from app.models.rental import Rental
from app.models.email_outbox import EmailOutbox
from app.models.user import User
from app.models.reservation import Reservation

def create_rental(
    db: Session,
    user_id: int,
    book_id: int,
    rental_period_days: int,
    idempotency_key: str
):
    request_text = (
        f"{book_id}:{rental_period_days}"
    )

    request_hash = hashlib.sha256(
        request_text.encode()
    ).hexdigest()

    existing_rental = (
        db.query(Rental)
        .filter(
            Rental.user_id == user_id,
            Rental.idempotency_key
            == idempotency_key
        )
        .first()
    )

    if existing_rental is not None:

        if (
            existing_rental.request_hash
            != request_hash
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Idempotency-Key was already used "
                    "for a different request"
                )
            )

        return {
            "rentalId": existing_rental.id,
            "bookId": existing_rental.book_id,
            "bookCopyId":
                existing_rental.book_copy_id,
            "startDate":
                existing_rental.start_date,
            "dueDate":
                existing_rental.due_date,
            "status":
                existing_rental.status
        }
    
    book = (
        db.query(Book)
        .filter(Book.id == book_id)
        .first()
    )

    user = (
        db.query(User)
        .filter(User.id == user_id)
        .first()
    )

    if book is None:
        raise HTTPException(
            status_code=404,
            detail="Book not found"
        )

    ready_reservation = (
        db.query(Reservation)
        .filter(
            Reservation.book_id == book_id,
            Reservation.status == "ready"
        )
        .order_by(
            Reservation.id.asc()
        )
        .first()
    )

    copy = (
        db.query(BookCopy)
        .filter(
            BookCopy.book_id == book_id,
            BookCopy.status == "available"
        )
        .with_for_update()
        .first()
    )
    if (
        copy is None
        and ready_reservation is not None
        and ready_reservation.user_id == user_id
    ):
        copy = (
            db.query(BookCopy)
            .filter(
                BookCopy.book_id == book_id,
                BookCopy.status == "reserved"
            )
            .with_for_update()
            .first()
        )

    if copy is None:
        if (
            ready_reservation is not None
            and ready_reservation.user_id
            != user_id
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "This book is currently reserved "
                    "for another user"
                )
            )

        raise HTTPException(
            status_code=409,
            detail="No copy is currently available"
        )
    
    try:
        allowed_statuses = [
            "available"
        ]

        if (
            ready_reservation is not None
            and ready_reservation.user_id
            == user_id
        ):
            allowed_statuses.append(
                "reserved"
            )

        copy = (
            db.query(BookCopy)
            .filter(
                BookCopy.book_id == book_id,
                BookCopy.status.in_(
                    allowed_statuses
                )
            )
            .with_for_update()
            .first()
        )

        if copy is None:
            raise HTTPException(
                status_code=409,
                detail="No copy is currently available"
            )

        start_date = date.today()

        due_date = (
            start_date
            + timedelta(days=rental_period_days)
        )

        rental = Rental(
            user_id=user_id,
            book_id=book_id,
            book_copy_id=copy.id,
            start_date=start_date,
            due_date=due_date,
            status="active",
            idempotency_key=idempotency_key,
            request_hash=request_hash
        )

        copy.status = "rented"

        if (
            ready_reservation is not None
            and ready_reservation.user_id
            == user_id
        ):
            ready_reservation.status = (
                "fulfilled"
            )
            
        email_job = EmailOutbox(
            recipient=user.email,
            subject="BookRent rental confirmation",
            body=(
                f"You successfully rented "
                f"{book.title}. "
                f"Your due date is {due_date}."
            ),
            status="pending",
            retry_count=0
        )

        db.add(rental)
        db.add(email_job)

        db.commit()
        db.refresh(rental)

        return {
            "rentalId": rental.id,
            "bookId": book_id,
            "bookCopyId": copy.id,
            "startDate": start_date,
            "dueDate": due_date,
            "status": rental.status
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise

def get_user_rentals(
    db: Session,
    user_id: int
):
    rentals = (
        db.query(Rental)
        .filter(
            Rental.user_id == user_id
        )
        .order_by(
            Rental.id.desc()
        )
        .all()
    )

    result = []

    for rental in rentals:
        result.append({
            "rentalId": rental.id,
            "bookId": rental.book_id,
            "bookCopyId": rental.book_copy_id,
            "startDate": rental.start_date,
            "dueDate": rental.due_date,
            "status": rental.status
        })

    return result

def return_rental(
    db: Session,
    rental_id: int
):
    rental = (
        db.query(Rental)
        .filter(
            Rental.id == rental_id
        )
        .with_for_update()
        .first()
    )

    if rental is None:
        raise HTTPException(
            status_code=404,
            detail="Rental not found"
        )

    if rental.status != "active":
        raise HTTPException(
            status_code=409,
            detail="Rental is not active"
        )

    copy = (
        db.query(BookCopy)
        .filter(
            BookCopy.id
            == rental.book_copy_id
        )
        .with_for_update()
        .first()
    )

    if copy is None:
        raise HTTPException(
            status_code=404,
            detail="Book copy not found"
        )

    user = (
        db.query(User)
        .filter(
            User.id == rental.user_id
        )
        .first()
    )

    book = (
        db.query(Book)
        .filter(
            Book.id == rental.book_id
        )
        .first()
    )

    try:
        rental.status = "returned"

        waiting_reservation = (
            db.query(Reservation)
            .filter(
                Reservation.book_id
                == rental.book_id,
                Reservation.status
                == "waiting"
            )
            .order_by(
                Reservation.id.asc()
            )
            .with_for_update()
            .first()
        )

        if waiting_reservation is None:
            copy.status = "available"

        else:
            waiting_user = (
                db.query(User)
                .filter(
                    User.id
                    == waiting_reservation.user_id
                )
                .first()
            )

            waiting_reservation.status = "ready"

            copy.status = "reserved"

            reservation_email = EmailOutbox(
                recipient=waiting_user.email,
                subject="Your reserved book is ready",
                body=(
                    f"{book.title} is now available "
                    "for your reservation. "
                    "Please log in to BookRent "
                    "to rent the book."
                ),
                status="pending",
                retry_count=0
            )

            db.add(
                reservation_email
            )

        email_job = EmailOutbox(
            recipient=user.email,
            subject="BookRent return confirmation",
            body=(
                f"Your return of {book.title} "
                "has been confirmed by BookRent. "
                f"Rental ID: {rental.id}."
            ),
            status="pending",
            retry_count=0
        )

        db.add(email_job)

        db.commit()
        db.refresh(rental)

        return {
            "rentalId":
                rental.id,

            "bookId":
                rental.book_id,

            "bookCopyId":
                rental.book_copy_id,

            "status":
                rental.status,

            "bookCopyStatus":
                copy.status,

            "reservationReady":
                (
                    waiting_reservation.id
                    if waiting_reservation
                    is not None
                    else None
                ),

            "notification":
                "Return notifications queued"
        }

    except Exception:
        db.rollback()
        raise