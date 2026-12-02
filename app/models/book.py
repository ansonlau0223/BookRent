from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.tag import book_tags

class Book(Base):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    title: Mapped[str] = mapped_column(
        String(255)
    )

    author: Mapped[str] = mapped_column(
        String(255)
    )

    genre: Mapped[str] = mapped_column(
        String(100)
    )

    publication_year: Mapped[int] = mapped_column()

    description: Mapped[str] = mapped_column(
        Text
    )

    tags: Mapped[list["Tag"]] = relationship(
        secondary=book_tags,
        back_populates="books"
    )

    reviews: Mapped[list["Review"]] = relationship(
        back_populates="book"
    )
    
    copies: Mapped[list["BookCopy"]] = relationship(
        back_populates="book"
    )


class BookCopy(Base):
    __tablename__ = "book_copies"

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True
    )

    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id")
    )

    status: Mapped[str] = mapped_column(
        String(50),
        default="available"
    )

    book: Mapped["Book"] = relationship(
        back_populates="copies"
    )