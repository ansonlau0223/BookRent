from datetime import date
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Genre = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
TagName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class AdminBookCreate(BaseModel):
    title: Title
    author: Title
    genre: Genre
    publicationYear: int = Field(ge=1, le=date.today().year + 1)
    description: NonBlank
    tags: list[TagName] = Field(default_factory=list)


class AdminBookUpdate(BaseModel):
    title: Title | None = None
    author: Title | None = None
    genre: Genre | None = None
    publicationYear: int | None = Field(default=None, ge=1, le=date.today().year + 1)
    description: NonBlank | None = None
    tags: list[TagName] | None = None

    @field_validator("title", "author", "genre", "publicationYear", "description", "tags", mode="before")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        return value
