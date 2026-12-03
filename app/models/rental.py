from datetime import date

from sqlalchemy import Date, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Rental(Base):
    __tablename__ = "rentals"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_rental_user_idempotency"
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id")
    )

    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id")
    )

    book_copy_id: Mapped[str] = mapped_column(
        ForeignKey("book_copies.id")
    )

    start_date: Mapped[date] = mapped_column(
        Date
    )

    due_date: Mapped[date] = mapped_column(
        Date
    )

    status: Mapped[str] = mapped_column(
        String(50),
        default="active"
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    request_hash: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True
    )

    pickup_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="awaiting_pickup", server_default="awaiting_pickup"
    )

    pickup_location: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True
    )
