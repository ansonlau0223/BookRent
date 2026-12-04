import hashlib
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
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
from app.models.email_outbox import EmailOutbox
from app.core.config import settings
from app.core.verification import new_verification_nonce, verification_marker, verification_token


VERIFICATION_LIFETIME = timedelta(hours=24)
RESEND_COOLDOWN = timedelta(seconds=60)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def queue_verification(db: Session, user: User):
    nonce = new_verification_nonce()
    token = verification_token(nonce)
    user.email_verification_token_hash = token_hash(token)
    user.email_verification_expires_at = datetime.now(timezone.utc) + VERIFICATION_LIFETIME
    # A URL fragment is not sent to the server in HTTP access logs.
    url = f"{settings.app_base_url.rstrip('/')}/verify-email.html#token={verification_marker(nonce)}"
    db.add(EmailOutbox(
        recipient=user.email,
        subject="Verify your BookRent account",
        body=("Welcome to BookRent.\n\nVerify your email address by opening:\n"
              f"{url}\n\nThis link expires in 24 hours.\n\n"
              "If you did not create this account, you can ignore this email."),
        status="pending", retry_count=0, next_attempt_at=None,
    ))


def verify_email(db: Session, token: str):
    user = db.query(User).filter(User.email_verification_token_hash == token_hash(token)).with_for_update().first()
    if user is None or user.email_verified or user.email_verification_expires_at is None:
        raise HTTPException(status_code=400, detail="Invalid verification link.")
    expires = user.email_verification_expires_at
    if expires.tzinfo is None:  # SQLite stores timezone-aware values without an offset.
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Verification link expired. Please request a new email.")
    user.email_verified = True
    user.email_verification_token_hash = None
    user.email_verification_expires_at = None
    db.commit()


def resend_verification(db: Session, email: str):
    user = db.query(User).filter(User.email == email).with_for_update().first()
    if user is not None and not user.email_verified:
        # Limit repeated sends for the same account without revealing its state.
        expires = user.email_verification_expires_at
        if expires is not None and expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires is None or expires - VERIFICATION_LIFETIME + RESEND_COOLDOWN <= datetime.now(timezone.utc):
            queue_verification(db, user)
            db.commit()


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
        db.flush()
    except IntegrityError:
        db.rollback()
        return None

    try:
        queue_verification(db, user)
        db.commit()
        db.refresh(user)
        return user
    except Exception:
        db.rollback()
        raise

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

    if not user.email_verified:
        raise HTTPException(status_code=403, detail="Please verify your email before logging in.")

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
