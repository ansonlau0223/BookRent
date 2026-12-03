from app.ai.provider import AIProvider
from app.schemas.ai_search import (
    AIResponse,
    AISearchFilters
)


class RuleBasedProvider(AIProvider):

    def handle_message(
        self,
        message: str,
        page_context=None,
        catalog_context=None
    ) -> AIResponse:

        message_lower = message.lower()

        if (
            page_context is not None
            and page_context.role == "admin"
            and (
                "manage books" in message_lower
                or "add a book" in message_lower
                or "add another copy" in message_lower
            )
        ):
            return AIResponse(
                intent="WEBSITE_GUIDANCE",
                message="Manage books and copies in the admin catalog.",
                page="/admin.html",
                target="admin-catalog"
            )

        if "register" in message_lower or "sign up" in message_lower:
            return AIResponse(
                intent="WEBSITE_GUIDANCE",
                message="Use the Register form to create an account.",
                page="/register.html",
                target="register"
            )

        if "login" in message_lower:
            return AIResponse(
                intent="WEBSITE_GUIDANCE",
                message=(
                    "Use the Login form to sign in."
                ),
                page="/login.html",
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

        if (
            "my rental" in message_lower
            or "my rentals" in message_lower
        ):
            return AIResponse(
                intent="WEBSITE_GUIDANCE",
                message=(
                    "Your rentals are shown "
                    "on your Profile page."
                ),
                page="/profile.html",
                target="profile-rentals"
            )

        if (
            "my reservation" in message_lower
            or "my reservations" in message_lower
        ):
            return AIResponse(
                intent="WEBSITE_GUIDANCE",
                message=(
                    "Your reservations are shown "
                    "on your Profile page."
                ),
                page="/profile.html",
                target="profile-reservations"
            )

        if "profile" in message_lower:
            return AIResponse(
                intent="WEBSITE_GUIDANCE",
                message=(
                    "You can open your Profile "
                    "to view your account."
                ),
                page="/profile.html",
                target="profile"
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

        if "object oriented" in message_lower:
            tags.append(
                "object-oriented"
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
            message=(
                "I will search the BookRent catalog."
            ),
            filters=AISearchFilters(
                genre=genre,
                tags=tags if tags else None,
                available=available,
                sort=sort
            )
        )