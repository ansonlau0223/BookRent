from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Literal
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.book import BookResponse
from app.services.book_service import get_all_books, get_book_by_id
from app.api.dependencies import get_current_user
from app.models.user import User
from app.schemas.review import (
    ReviewCreate,
    ReviewResponse,
    ReviewListResponse
)
from app.services.review_service import (
    create_review,
    get_book_reviews
)


router = APIRouter(
    prefix="/books",
    tags=["books"]
)


@router.get(
    "",
    response_model=list[BookResponse]
)
def list_books(
    genre: str | None = None,
    tag: list[str] | None = Query(default=None),
    tagMode: Literal["all", "any"] = "all",
    available: bool | None = None,
    minYear: int | None = None,
    minRating: float | None = None,
    search: str | None = None,
    sort: str | None = None,
    db: Session = Depends(get_db)
):
    return get_all_books(
        db,
        genre=genre,
        tags=tag,
        tag_mode=tagMode,
        available=available,
        min_year=minYear,
        min_rating=minRating,
        search=search,
        sort=sort
    )


@router.get(
    "/{book_id}",
    response_model=BookResponse
)
def get_book(
    book_id: int,
    db: Session = Depends(get_db)
):
    book = get_book_by_id(
        db,
        book_id
    )

    if book is None:
        raise HTTPException(
            status_code=404,
            detail="Book not found"
        )

    return book

@router.post(
    "/{book_id}/reviews",
    response_model=ReviewResponse,
    status_code=201
)
def add_review(
    book_id: int,
    review_data: ReviewCreate,
    current_user: User = Depends(
        get_current_user
    ),
    db: Session = Depends(get_db)
):
    return create_review(
        db=db,
        user_id=current_user.id,
        book_id=book_id,
        rating=review_data.rating,
        comment=review_data.comment
    )

@router.get(
    "/{book_id}/reviews",
    response_model=ReviewListResponse
)
def list_book_reviews(
    book_id: int,
    db: Session = Depends(get_db)
):
    return get_book_reviews(
        db=db,
        book_id=book_id
    )