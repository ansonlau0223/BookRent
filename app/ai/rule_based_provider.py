from app.ai.provider import AIProvider
from app.schemas.ai_search import (
    AIResponse,
    AISearchFilters
)


class RuleBasedProvider(AIProvider):

    def interpret_search(
        self,
        query: str
    ) -> AISearchFilters:

        query_lower = query.lower()

        genre = None
        tags = []
        available = None
        sort = None

        if "software engineering" in query_lower:
            genre = "Software Engineering"

        if "computer science" in query_lower:
            genre = "Computer Science"

        if "beginner" in query_lower:
            tags.append(
                "beginner-friendly"
            )

        if "practical" in query_lower:
            tags.append(
                "practical"
            )

        if "object oriented" in query_lower:
            tags.append(
                "object-oriented"
            )

        if "available" in query_lower:
            available = True

        if (
            "highest rated" in query_lower
            or "best rated" in query_lower
        ):
            sort = "rating_desc"

        return AISearchFilters(
            genre=genre,
            tags=tags if tags else None,
            available=available,
            sort=sort
        )

class RuleBasedProvider(AIProvider):

    def handle_message(
        self,
        message: str
    ) -> AIResponse:

        message_lower = message.lower()

        if "login" in message_lower:
            return AIResponse(
                intent="WEBSITE_GUIDANCE",
                message=(
                    "The Login button is in the "
                    "Register / Login section near "
                    "the top of the page."
                ),
                target="login"
            )

        if (
            "rent" in message_lower
            and "reserve" in message_lower
        ):
            return AIResponse(
                intent="HELP",
                message=(
                    "Rent is used when a physical "
                    "copy is available. Reserve is "
                    "used when no copies are available."
                )
            )

        genre = None
        tags = []
        available = None
        sort = None

        if "software engineering" in message_lower:
            genre = "Software Engineering"

        if "computer science" in message_lower:
            genre = "Computer Science"

        if "beginner" in message_lower:
            tags.append(
                "beginner-friendly"
            )

        if "practical" in message_lower:
            tags.append(
                "practical"
            )

        if "available" in message_lower:
            available = True

        if (
            "highest rated" in message_lower
            or "best rated" in message_lower
        ):
            sort = "rating_desc"

        return AIResponse(
            intent="SEARCH",
            message="I will search the BookRent catalog.",
            filters=AISearchFilters(
                genre=genre,
                tags=tags if tags else None,
                available=available,
                sort=sort
            )
        )