from datetime import datetime

from pydantic import BaseModel, Field


class ReviewCreate(BaseModel):
    rating: int = Field(
        ge=1,
        le=5
    )

    comment: str | None = None


class ReviewResponse(BaseModel):
    reviewId: int
    bookId: int
    userId: int
    rating: int
    comment: str | None
    createdAt: datetime

class ReviewListResponse(BaseModel):
    averageRating: float | None
    reviewCount: int
    reviews: list[ReviewResponse]