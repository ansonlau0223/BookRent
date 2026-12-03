from typing import Literal

from pydantic import BaseModel

class AIPageContext(BaseModel):
    loggedIn: bool
    visibleTargets: list[str]
    role: str | None = None
    currentPage: str | None = None

class AISearchRequest(BaseModel):
    query: str
    pageContext: AIPageContext | None = None


class AISearchFilters(BaseModel):
    search: str | None = None
    genre: str | None = None
    tags: list[str] | None = None
    available: bool | None = None
    minYear: int | None = None
    minRating: float | None = None
    sort: str | None = None


class AIResponse(BaseModel):
    intent: Literal[
        "SEARCH",
        "WEBSITE_GUIDANCE",
        "HELP",
        "RECOMMENDATION"
    ]

    message: str

    page: str | None = None
    target: str | None = None

    filters: AISearchFilters | None = None