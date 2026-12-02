from abc import ABC, abstractmethod

from app.schemas.ai_search import AIResponse


class AIProvider(ABC):

    @abstractmethod
    def handle_message(
        self,
        message: str,
        page_context=None,
        catalog_context=None
    ) -> AIResponse:
        pass