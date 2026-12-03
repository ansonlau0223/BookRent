from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token
)
from app.models.user import User
from app.models.rental import Rental
from app.models.reservation import Reservation
from app.models.review import Review


def create_user(
    db: Session,
    email: str,
    password: str
):
    existing_user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if existing_user is not None:
        return None

    user = User(
        email=email,
        password_hash=hash_password(password),
        role="user"
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)

        return user

    except IntegrityError:
        db.rollback()
        return None

def login_user(
    db: Session,
    email: str,
    password: str
):
    user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if user is None:
        return None

    password_is_correct = verify_password(
        password,
        user.password_hash
    )

    if not password_is_correct:
        return None

    token = create_access_token(
        user.id,
        user.role
    )

    return token

def get_user_profile(
    db: Session,
    user_id: int
):
    user = (
        db.query(User)
        .filter(
            User.id == user_id
        )
        .first()
    )

    if user is None:
        return None

    active_rentals = (
        db.query(Rental)
        .filter(
            Rental.user_id == user_id,
            Rental.status == "active"
        )
        .count()
    )

    active_reservations = (
        db.query(Reservation)
        .filter(
            Reservation.user_id == user_id,
            Reservation.status.in_(
                [
                    "waiting",
                    "ready"
                ]
            )
        )
        .count()
    )

    review_count = (
        db.query(Review)
        .filter(
            Review.user_id == user_id
        )
        .count()
    )

    return {
        "id":
            user.id,

        "email":
            user.email,

        "role":
            user.role,

        "activeRentals":
            active_rentals,

        "activeReservations":
            active_reservations,

        "reviewCount":
            review_count
    }