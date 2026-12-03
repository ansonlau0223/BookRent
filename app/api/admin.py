from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import date

from app.models.book import Book, BookCopy
from app.models.tag import Tag
from app.models.user import User
from app.models.rental import Rental
from app.models.reservation import Reservation
from app.db.session import get_db
from app.models.email_outbox import EmailOutbox
from app.api.dependencies import require_admin
from app.services.email_service import send_email_job
from app.services.rental_service import confirm_pickup, return_rental
from app.services.reservation_service import cancel_reservation
from app.schemas.admin_book import AdminBookCreate, AdminBookUpdate
from app.services import admin_catalog_service


router = APIRouter(
    prefix="/admin",
    tags=["admin"]
)


@router.get("/dashboard")
def admin_dashboard(
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    total_books = (
        db.query(Book).count()
    )

    total_users = (
        db.query(User).count()
    )

    active_rentals = (
        db.query(Rental)
        .filter(
            Rental.status == "active"
        )
        .count()
    )

    overdue_rentals = (
        db.query(Rental)
        .filter(
            Rental.status == "active",
            Rental.due_date < date.today()
        )
        .count()
    )

    waiting_reservations = (
        db.query(Reservation)
        .filter(
            Reservation.status == "waiting"
        )
        .count()
    )

    failed_emails = (
        db.query(EmailOutbox)
        .filter(
            EmailOutbox.status == "failed"
        )
        .count()
    )

    return {
        "adminEmail":
            current_admin.email,

        "totalBooks":
            total_books,

        "totalUsers":
            total_users,

        "activeRentals":
            active_rentals,

        "overdueRentals":
            overdue_rentals,

        "waitingReservations":
            waiting_reservations,

        "failedEmails":
            failed_emails
    }

@router.get("/failed-emails")
def get_failed_emails(
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    failed_jobs = (
        db.query(EmailOutbox)
        .filter(
            EmailOutbox.status == "failed"
        )
        .order_by(
            EmailOutbox.id.desc()
        )
        .all()
    )

    return [
        {
            "id": job.id,
            "recipient": job.recipient,
            "subject": job.subject,
            "status": job.status,
            "retryCount": job.retry_count,
            "createdAt": job.created_at,
            "nextAttemptAt": job.next_attempt_at
        }
        for job in failed_jobs
    ]

@router.post(
    "/failed-emails/{job_id}/retry"
)
def retry_failed_email(
    job_id: int,
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    email_job = (
        db.query(EmailOutbox)
        .filter(
            EmailOutbox.id == job_id
        )
        .with_for_update()
        .first()
    )

    if email_job is None:
        raise HTTPException(
            status_code=404,
            detail="Email job not found"
        )

    if email_job.status != "failed":
        raise HTTPException(
            status_code=409,
            detail="Email job is not failed"
        )

    email_job.status = "pending"
    email_job.retry_count = 0
    email_job.next_attempt_at = None

    db.commit()
    db.refresh(email_job)

    try:
        send_email_job(
            db,
            email_job
        )

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Email retry failed"
        )

    return {
        "id": email_job.id,
        "status": email_job.status,
        "retryCount": email_job.retry_count
    }

@router.post("/failed-emails/{job_id}/mark-manually-sent")
def mark_email_manually_sent(
    job_id: int,
    current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    job = db.query(EmailOutbox).filter(EmailOutbox.id == job_id).with_for_update().first()
    if job is None:
        raise HTTPException(status_code=404, detail="Email job not found")
    if job.status != "failed":
        raise HTTPException(status_code=409, detail="Email job is not failed")
    job.status = "sent_manually"
    job.next_attempt_at = None
    db.commit()
    return {"id": job.id, "status": job.status, "retryCount": job.retry_count}

@router.get("/rentals/active")
def get_active_rentals(
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    rentals = (
        db.query(Rental)
        .filter(
            Rental.status == "active"
        )
        .order_by(
            Rental.due_date.asc()
        )
        .all()
    )

    return [
        {
            "id": rental.id,
            "userId": rental.user_id,
            "bookId": rental.book_id,
            "bookCopyId": rental.book_copy_id,
            "startDate": rental.start_date,
            "dueDate": rental.due_date,
            "pickupLocation": rental.pickup_location,
            "pickupStatus": rental.pickup_status,
            "status": rental.status
        }
        for rental in rentals
    ]


@router.get("/rentals/overdue")
def get_overdue_rentals(
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    rentals = (
        db.query(Rental)
        .filter(
            Rental.status == "active",
            Rental.due_date < date.today()
        )
        .order_by(
            Rental.due_date.asc()
        )
        .all()
    )

    return [
        {
            "id": rental.id,
            "userId": rental.user_id,
            "bookId": rental.book_id,
            "bookCopyId": rental.book_copy_id,
            "startDate": rental.start_date,
            "dueDate": rental.due_date,
            "pickupLocation": rental.pickup_location,
            "pickupStatus": rental.pickup_status,
            "status": rental.status
        }
        for rental in rentals
    ]

@router.post(
    "/rentals/{rental_id}/cancel"
)
def admin_cancel_rental(
    rental_id: int,
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    return return_rental(db=db, rental_id=rental_id, admin_cancel=True)

@router.post(
    "/reservations/{reservation_id}/cancel"
)
def admin_cancel_reservation(
    reservation_id: int,
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    reservation = cancel_reservation(
        db=db, user_id=current_admin.id,
        reservation_id=reservation_id, admin=True
    )
    return {
        "reservationId": reservation.id,
        "status": reservation.status,
        "notification": "Email notification queued"
    }

@router.post(
    "/rentals/{rental_id}/return"
)
def admin_return_rental(
    rental_id: int,
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    return return_rental(
        db=db,
        rental_id=rental_id
    )

@router.get("/reservations")
def get_all_reservations(
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    reservations = (
        db.query(Reservation)
        .order_by(
            Reservation.id.desc()
        )
        .all()
    )

    return [
        {
            "id":
                reservation.id,

            "userId":
                reservation.user_id,

            "bookId":
                reservation.book_id,

            "status":
                reservation.status,

            "createdAt":
                reservation.created_at
        }
        for reservation in reservations
    ]

@router.get("/users")
def get_all_users(
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    users = (
        db.query(User)
        .order_by(
            User.id.asc()
        )
        .all()
    )

    result = []

    for user in users:
        active_rentals = (
            db.query(Rental)
            .filter(
                Rental.user_id == user.id,
                Rental.status == "active"
            )
            .count()
        )

        active_reservations = (
            db.query(Reservation)
            .filter(
                Reservation.user_id == user.id,
                Reservation.status.in_(
                    [
                        "waiting",
                        "ready"
                    ]
                )
            )
            .count()
        )

        result.append({
            "id":
                user.id,

            "email":
                user.email,

            "role":
                user.role,

            "activeRentals":
                active_rentals,

            "activeReservations":
                active_reservations
        })

    return result

@router.get("/books")
def list_admin_books(includeRetired: bool = False, current_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return admin_catalog_service.list_catalog(db, include_retired=includeRetired)


@router.post("/books", status_code=201)
def create_admin_book(request: AdminBookCreate, current_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return admin_catalog_service.create_book(db, request)


@router.put("/books/{book_id}")
def update_admin_book(book_id: int, request: AdminBookUpdate, current_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return admin_catalog_service.update_book(db, book_id, request)


@router.post("/books/{book_id}/copies", status_code=201)
def add_admin_book_copy(book_id: int, current_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return admin_catalog_service.add_copy(db, book_id)


@router.delete("/book-copies/{copy_id}")
def retire_admin_book_copy(copy_id: str, current_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Retire an available copy while preserving its rental and reservation history."""
    return admin_catalog_service.retire_copy(db, copy_id)


@router.get("/tags")
def list_admin_tags(current_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [tag.name for tag in db.query(Tag).order_by(Tag.name).all()]


@router.delete("/books/{book_id}")
def delete_admin_book(book_id: int, current_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return admin_catalog_service.delete_book(db, book_id)


@router.get("/tag-details")
def list_admin_tag_details(current_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return admin_catalog_service.list_tag_details(db)


@router.delete("/tags/{tag_id}")
def delete_admin_tag(tag_id: int, current_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return admin_catalog_service.delete_tag(db, tag_id)


@router.post("/rentals/{rental_id}/pickup")
def admin_confirm_pickup(rental_id: int, current_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return confirm_pickup(db, rental_id)
