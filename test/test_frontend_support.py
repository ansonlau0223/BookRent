from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.book import Book
from app.models.review import Review
from app.models.user import User


def test_book_detail_returns_required_rating_fields():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Book(id=1, title="Title", author="Author", genre="Fiction", publication_year=2020, description="Description"))
    db.add(User(id=1, email="reader@example.com", password_hash="hash", role="user"))
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app)
        result = client.get("/books/1")
        assert result.status_code == 200
        assert result.json()["averageRating"] is None and result.json()["reviewCount"] == 0
        db.add(Review(book_id=1, user_id=1, rating=4, comment="Good"))
        db.commit()
        result = client.get("/books/1")
        assert result.status_code == 200
        assert result.json()["averageRating"] == 4 and result.json()["reviewCount"] == 1
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_ai_page_context_remains_backward_compatible():
    from app.ai.openrouter_provider import OpenRouterProvider
    from app.schemas.ai_search import AIPageContext
    old_client = AIPageContext(loggedIn=False, visibleTargets=[])
    assert old_client.currentPage is None
    current = AIPageContext(loggedIn=True, visibleTargets=["profile-rentals"], currentPage="/profile.html")
    prompt = OpenRouterProvider()._build_system_prompt(page_context=current)
    assert "Current page: /profile.html" in prompt
