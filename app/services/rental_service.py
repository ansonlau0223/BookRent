from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
import hashlib
import json
from app.models.book import Book, BookCopy
from app.models.rental import Rental
from app.models.email_outbox import EmailOutbox
from app.models.user import User
from app.models.reservation import Reservation
from app.services.reservation_service import lock_book, promote_waiting_reservation

def create_rental(
    db: Session,
    user_id: int,
    book_id: int,
    rental_period_days: int,
    idempotency_key: str,
    pickup_location: str | None = None
):
    book = lock_book(db, book_id)

    pickup_location = pickup_location.strip() or None if pickup_location is not None else None
    # Keep the legacy hash for no location so old idempotency keys remain valid.
    if pickup_location is None:
        request_text = f"{book_id}:{rental_period_days}"
    else:
        request_text = json.dumps(
            [book_id, rental_period_days, pickup_location],
            ensure_ascii=False, separators=(",", ":")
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

    def replay(rental):
        if rental.request_hash != request_hash:
            raise HTTPException(
                status_code=409,
                detail="Idempotency-Key was already used for a different request"
            )
        return {
            "rentalId": rental.id,
            "bookId": rental.book_id,
            "bookCopyId": rental.book_copy_id,
            "startDate": rental.start_date,
            "dueDate": rental.due_date,
            "status": rental.status,
            "pickupLocation": rental.pickup_location,
            "pickupStatus": rental.pickup_status
        }

    if existing_rental is not None:
        return replay(existing_rental)

    user = db.query(User).filter(User.id == user_id).first()
    ready_reservation = (
        db.query(Reservation)
        .filter(
            Reservation.book_id == book_id,
            Reservation.user_id == user_id,
            Reservation.status == "ready"
        )
        .order_by(Reservation.id.asc())
        .with_for_update()
        .first()
    )

    try:
        if ready_reservation is not None:
            copy = (
                db.query(BookCopy)
                .filter(
                    BookCopy.id == ready_reservation.book_copy_id,
                    BookCopy.book_id == book_id
                )
                .with_for_update()
                .first()
            )
            if copy is None or copy.status != "reserved":
                raise HTTPException(status_code=409, detail="Reserved copy is unavailable")
        else:
            copy = (
                db.query(BookCopy)
                .filter(BookCopy.book_id == book_id, BookCopy.status == "available")
                .order_by(BookCopy.id.asc())
                .with_for_update()
                .first()
            )
            if copy is None:
                raise HTTPException(status_code=409, detail="No copy is currently available")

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
            request_hash=request_hash,
            pickup_location=pickup_location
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
                f"Your rental for {book.title} has been created and is awaiting pickup. "
                + (f"Pickup location: {pickup_location}. " if pickup_location else "")
                + f"Your due date is {due_date}."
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
            "status": rental.status,
            "pickupLocation": rental.pickup_location,
            "pickupStatus": rental.pickup_status
        }

    except IntegrityError as error:
        # Different books have different locks, but a user's idempotency key is
        # unique across all books. Resolve a concurrent insert after rollback.
        db.rollback()
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        sqlite_conflict = "UNIQUE constraint failed: rentals.user_id, rentals.idempotency_key" in str(error.orig)
        if constraint != "uq_rental_user_idempotency" and not sqlite_conflict:
            raise
        existing = db.query(Rental).filter(
            Rental.user_id == user_id,
            Rental.idempotency_key == idempotency_key
        ).first()
        if existing is not None:
            return replay(existing)
        raise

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
            "status": rental.status,
            "pickupLocation": rental.pickup_location,
            "pickupStatus": rental.pickup_status
        })

    return result

def return_rental(db: Session, rental_id: int, admin_cancel: bool = False):
    book_id = db.query(Rental.book_id).filter(Rental.id == rental_id).scalar()
    if book_id is None:
        raise HTTPException(status_code=404, detail="Rental not found")
    book = lock_book(db, book_id)
    rental = db.query(Rental).filter(Rental.id == rental_id).with_for_update().first()
    if rental is None:
        raise HTTPException(status_code=404, detail="Rental not found")
    if rental.status != "active":
        raise HTTPException(status_code=409, detail="Rental is not active")
    if not admin_cancel and rental.pickup_status != "picked_up":
        raise HTTPException(status_code=409, detail="Rental must be picked up before it can be returned")
    copy = db.query(BookCopy).filter(
        BookCopy.id == rental.book_copy_id, BookCopy.book_id == book_id
    ).with_for_update().first()
    if copy is None:
        raise HTTPException(status_code=404, detail="Book copy not found")
    if copy.status != "rented":
        raise HTTPException(status_code=409, detail="Rental copy is not rented")
    user = db.query(User).filter(User.id == rental.user_id).first()

    try:
        rental.status = "cancelled_by_admin" if admin_cancel else "returned"
        waiting_reservation = promote_waiting_reservation(db, book, copy)
        if admin_cancel:
            subject = "BookRent rental cancelled"
            body = (f"Your rental for {book.title} was cancelled by the BookRent "
                    f"administrator. Rental ID: {rental.id}.")
        else:
            subject = "BookRent return confirmation"
            body = (f"Your return of {book.title} has been confirmed by BookRent. "
                    f"Rental ID: {rental.id}.")
        db.add(EmailOutbox(
            recipient=user.email, subject=subject, body=body,
            status="pending", retry_count=0
        ))
        db.commit()
        return {
            "rentalId": rental.id,
            "bookId": rental.book_id,
            "bookCopyId": rental.book_copy_id,
            "status": rental.status,
            "bookCopyStatus": copy.status,
            "reservationReady": waiting_reservation.id if waiting_reservation else None,
            "notification": "Email notification queued" if admin_cancel else "Return notifications queued"
        }
    except Exception:
        db.rollback()
        raise


def confirm_pickup(db: Session, rental_id: int):
    try:
        rental = db.query(Rental).filter(Rental.id == rental_id).with_for_update().first()
        if rental is None:
            raise HTTPException(status_code=404, detail="Rental not found")
        if rental.status != "active":
            raise HTTPException(status_code=409, detail="Rental is not active")
        if rental.pickup_status != "awaiting_pickup":
            raise HTTPException(status_code=409, detail="Rental has already been picked up")
        rental.pickup_status = "picked_up"
        db.commit()
        return {"rentalId": rental.id, "status": rental.status, "pickupStatus": rental.pickup_status,
                "startDate": rental.start_date, "dueDate": rental.due_date}
    except Exception:
        db.rollback()
        raise
