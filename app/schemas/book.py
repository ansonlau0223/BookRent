from pydantic import BaseModel


class BookResponse(BaseModel):
    id: int
    title: str
    author: str
    genre: str
    publicationYear: int
    description: str
    tags: list[str]
    averageRating: float | None
    reviewCount: int
    availableCopies: int