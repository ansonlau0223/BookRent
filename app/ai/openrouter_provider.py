import json

import httpx

from app.ai.provider import AIProvider
from app.ai.site_context import SITE_CONTEXT
from app.core.config import settings
from app.schemas.ai_search import (
    AIResponse,
    AISearchFilters
)


class OpenRouterProvider(AIProvider):

    def handle_message(
        self,
        message: str,
        page_context=None,
        catalog_context=None
    ) -> AIResponse:

        if settings.openrouter_api_key is None:
            raise RuntimeError(
                "OPENROUTER_API_KEY is not configured"
            )

        response = httpx.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": (
                    f"Bearer "
                    f"{settings.openrouter_api_key}"
                ),
                "Content-Type": "application/json"
            },
            json={
                "model": settings.openrouter_model,

                "messages": [
                    {
                        "role": "system",
                        "content": self._build_system_prompt(
                            page_context=page_context,
                            catalog_context=catalog_context
                        )
                    },
                    {
                        "role": "user",
                        "content": message
                    }
                ],

                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "bookrent_response",
                        "strict": True,
                        "schema": self._response_schema()
                    }
                },

                "provider": {
                    "require_parameters": True
                },

                "plugins": [
                    {
                        "id": "response-healing"
                    }
                ]
            },
            timeout=30.0
        )

        response.raise_for_status()

        data = response.json()

        content = (
            data["choices"][0]["message"]["content"]
        )

        parsed = json.loads(content)

        filters_data = parsed["filters"]

        filters = None

        if filters_data is not None:
            filters = AISearchFilters(
                **filters_data
            )

        return AIResponse(
            intent=parsed["intent"],
            message=parsed["message"],
            page=parsed.get("page"),
            target=parsed["target"],
            filters=filters
        )

    def _build_system_prompt(
        self,
        page_context=None,
        catalog_context=None
    ) -> str:
        context_text = ""
        catalog_text = ""

        if catalog_context is not None:
            genres = catalog_context.get(
                "genres",
                []
            )

            tags = catalog_context.get(
                "tags",
                []
            )

            books = catalog_context.get(
                "books",
                []
            )

            catalog_text = (
                "\n\nCURRENT CATALOG FILTER VALUES\n"
                "Valid genres:\n"
                + "\n".join(
                    f"- {genre}"
                    for genre in genres
                )
                + "\n\nValid tags:\n"
                + "\n".join(
                    f"- {tag}"
                    for tag in tags
                )
                + "\n\nCURRENT BOOKS:\n"
                + "\n".join(
                    (
                        f"- ID {book['id']}: "
                        f"{book['title']} by "
                        f"{book['author']} "
                        f"({book['genre']}, "
                        f"{book['publicationYear']})"
                    )
                    for book in books
                )
            )

        if page_context is not None:
            context_text = (
                "\n\nCURRENT PAGE STATE\n"
                f"Logged in: {page_context.loggedIn}\n"
                f"Verified role: {page_context.role}\n"
                f"Current page: {page_context.currentPage}\n"
                "Visible UI targets:\n"
                + "\n".join(
                    f"- {target}"
                    for target
                    in page_context.visibleTargets
                )
            )

        return (
            SITE_CONTEXT
            + context_text
            + catalog_text
            + """

RESPONSE RULES

Choose exactly one intent:

SEARCH
- The user wants to find books.

RECOMMENDATION
- The user wants book suggestions.

WEBSITE_GUIDANCE
- The user needs help locating or using
  something on the BookRent website.

HELP
- The user asks how BookRent works or
  asks about its rules.

For WEBSITE_GUIDANCE:
- BookRent has these pages:

  /
  Home/catalog page with books and Rent/Reserve buttons.

  /login.html
  Login form; target login.

  /register.html
  Registration form; target register.

  /book.html
  Individual book details; the book ID is a query parameter.

  /profile.html
  User profile page.
  Contains account information,
  My Rentals and My Reservations.

  /admin.html
  Admin dashboard page.
  Contains admin-only system management.
  Only guide users there if they are an admin.

- If the requested feature is on the current page,
  set page to null and return the UI target.

- If the requested feature is on another page,
  return that page path and the target on that page.

- Only guide a user to the admin page when Verified role is admin.
- Known admin targets: admin-dashboard, admin-rentals, admin-overdue,
  admin-reservations, admin-users, admin-failed-emails, admin-catalog.
- Use admin-catalog for managing books or adding physical copies.

- Known profile targets:
  profile
  profile-rentals
  profile-reservations

- Prefer UI targets that are currently visible
  when staying on the current page.

- If the user needs to log in and is not logged in,
  guide them to the Login button on /login.html.

- Never invent a page or UI target.

For SEARCH and RECOMMENDATION:
- Searching and browsing books does NOT require login.
- Do not tell the user to log in for search or recommendations.
- Return filters that represent the request.
- Never invent a book.
- Never claim a book is available yourself.
- The BookRent database will provide results.
- Only use genres from the Valid genres list.
- Only use tags from the Valid tags list.
- If a concept is already represented by genre or tags,
  do not repeat it inside search.
- Use search only for title, author, or description keywords.
- Never put genre names or tag names inside search.
- Never put the user's full sentence into search.
- If no useful text-search keyword remains, set search to null.
- Only set available=true if the user explicitly asks for
  available books.
- Only set available=false if the user explicitly asks for
  unavailable books.
- Otherwise set available to null.
- Only use these sort values:
  rating_desc
  year_desc
  year_asc
  title_asc
  availability_desc
- If the user did not request sorting, set sort to null.

Always give a short helpful message.
"""
        )

    def _response_schema(
        self
    ) -> dict:

        return {
            "type": "object",

            "properties": {
                "intent": {
                    "type": "string",
                    "enum": [
                        "SEARCH",
                        "WEBSITE_GUIDANCE",
                        "HELP",
                        "RECOMMENDATION"
                    ]
                },

                "message": {
                    "type": "string"
                },

                "page": {
                    "anyOf": [
                        {
                            "type": "string",
                            "enum": [
                                "/",
                                "/login.html",
                                "/register.html",
                                "/book.html",
                                "/profile.html",
                                "/admin.html"
                            ]
                        },
                        {
                            "type": "null"
                        }
                    ]
                },

                "target": {
                    "type": [
                        "string",
                        "null"
                    ]
                },

                "filters": {
                    "anyOf": [
                        {
                            "type": "object",

                            "properties": {
                                "search": {
                                    "type": [
                                        "string",
                                        "null"
                                    ]
                                },

                                "genre": {
                                    "type": [
                                        "string",
                                        "null"
                                    ]
                                },

                                "tags": {
                                    "anyOf": [
                                        {
                                            "type": "array",
                                            "items": {
                                                "type": "string"
                                            }
                                        },
                                        {
                                            "type": "null"
                                        }
                                    ]
                                },

                                "available": {
                                    "type": [
                                        "boolean",
                                        "null"
                                    ]
                                },

                                "minYear": {
                                    "type": [
                                        "integer",
                                        "null"
                                    ]
                                },

                                "minRating": {
                                    "type": [
                                        "number",
                                        "null"
                                    ]
                                },

                                "sort": {
                                    "anyOf": [
                                        {
                                            "type": "string",
                                            "enum": [
                                                "rating_desc",
                                                "year_desc",
                                                "year_asc",
                                                "title_asc",
                                                "availability_desc"
                                            ]
                                        },
                                        {
                                            "type": "null"
                                        }
                                    ]
                                }
                            },

                            "required": [
                                "search",
                                "genre",
                                "tags",
                                "available",
                                "minYear",
                                "minRating",
                                "sort"
                            ],

                            "additionalProperties": False
                        },

                        {
                            "type": "null"
                        }
                    ]
                }
            },

            "required": [
                "intent",
                "message",
                "page",
                "target",
                "filters"
            ],

            "additionalProperties": False
        }