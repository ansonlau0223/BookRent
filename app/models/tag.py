from sqlalchemy import Column, ForeignKey, Integer, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


book_tags = Table(
    "book_tags",
    Base.metadata,
    Column(
        "book_id",
        ForeignKey("books.id"),
        primary_key=True
    ),
    Column(
        "tag_id",
        ForeignKey("tags.id"),
        primary_key=True
    )
)


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    name: Mapped[str] = mapped_column(
        String(100),
        unique=True
    )

    books: Mapped[list["Book"]] = relationship(
        secondary=book_tags,
        back_populates="tags"
    )