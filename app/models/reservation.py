from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Reservation(Base):
    __tablename__ = "reservations"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id")
    )

    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id")
    )

    book_copy_id: Mapped[str | None] = mapped_column(
        String(50),
        ForeignKey("book_copies.id"),
        nullable=True
    )

    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=lambda: datetime.now(timezone.utc)
    )

    status: Mapped[str] = mapped_column(
        String(50),
        default="waiting"
    )
    