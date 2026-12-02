from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.book import Book
from app.models.review import Review


def create_review(
    db: Session,
    user_id: int,
    book_id: int,
    rating: int,
    comment: str | None
):
    book = (
        db.query(Book)
        .filter(
            Book.id == book_id
        )
        .first()
    )

    if book is None:
        raise HTTPException(
            status_code=404,
            detail="Book not found"
        )

    existing_review = (
        db.query(Review)
        .filter(
            Review.user_id == user_id,
            Review.book_id == book_id
        )
        .first()
    )

    if existing_review is not None:
        raise HTTPException(
            status_code=409,
            detail="You have already reviewed this book"
        )

    review = Review(
        user_id=user_id,
        book_id=book_id,
        rating=rating,
        comment=comment
    )

    try:
        db.add(review)
        db.commit()
        db.refresh(review)

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="You have already reviewed this book"
        )

    return {
        "reviewId": review.id,
        "bookId": review.book_id,
        "userId": review.user_id,
        "rating": review.rating,
        "comment": review.comment,
        "createdAt": review.created_at
    }

def get_book_reviews(
    db: Session,
    book_id: int
):
    book = (
        db.query(Book)
        .filter(
            Book.id == book_id
        )
        .first()
    )

    if book is None:
        raise HTTPException(
            status_code=404,
            detail="Book not found"
        )

    reviews = (
        db.query(Review)
        .filter(
            Review.book_id == book_id
        )
        .order_by(
            Review.created_at.desc()
        )
        .all()
    )

    review_count = len(reviews)

    if review_count == 0:
        average_rating = None

    else:
        total_rating = sum(
            review.rating
            for review in reviews
        )

        average_rating = round(
            total_rating / review_count,
            1
        )

    return {
        "averageRating": average_rating,
        "reviewCount": review_count,
        "reviews": [
            {
                "reviewId": review.id,
                "bookId": review.book_id,
                "userId": review.user_id,
                "rating": review.rating,
                "comment": review.comment,
                "createdAt": review.created_at
            }
            for review in reviews
        ]
    }