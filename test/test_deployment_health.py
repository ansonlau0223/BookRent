import asyncio
from unittest.mock import Mock

from fastapi.testclient import TestClient

import app.main as main_module
from app.core.config import Settings


def test_neon_url_uses_psycopg_and_preserves_tls_and_encoded_password():
    url = "postgresql://reader:pass%40word@db.example.test/books?sslmode=require&channel_binding=require"
    config = Settings(database_url=url, jwt_secret="test", admin_password="test", _env_file=None)
    assert config.database_url == url.replace("postgresql://", "postgresql+psycopg://", 1)
    from sqlalchemy.engine import make_url
    parsed = make_url(config.database_url)
    assert parsed.get_driver_name() == "psycopg"
    assert parsed.password == "pass@word"
    assert parsed.query["sslmode"] == "require"
    assert parsed.query["channel_binding"] == "require"


def test_static_pages_and_assets_are_served_same_origin():
    client = TestClient(main_module.app)
    for path in ("/", "/login.html", "/register.html", "/verify-email.html", "/book.html",
                 "/profile.html", "/admin.html", "/admin-book.html", "/admin-copies.html",
                 "/admin-tags.html", "/css/styles.css", "/js/common.js", "/js/verify-email.js"):
        assert client.get(path).status_code == 200, path


def test_assistant_falls_back_without_openrouter_key(monkeypatch):
    from app.services import ai_service
    from app.core.config import settings
    monkeypatch.setattr(settings, "openrouter_api_key", None)
    monkeypatch.setattr(ai_service, "get_ai_catalog_context", lambda db: {"genres": [], "tags": [], "books": []})
    monkeypatch.setattr(ai_service, "find_book_in_message", lambda db, message: None)
    monkeypatch.setattr(ai_service, "get_all_books", lambda **kwargs: [])
    result = ai_service.handle_ai_message(db=None, message="How do I log in?")
    assert result["message"] and result["intent"]


def test_readiness_reports_database_success(monkeypatch):
    db = Mock()
    monkeypatch.setattr(main_module, "SessionLocal", lambda: db)
    response = TestClient(main_module.app).get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    db.execute.assert_called_once()
    db.close.assert_called_once()


def test_readiness_reports_database_failure(monkeypatch):
    db = Mock()
    db.execute.side_effect = RuntimeError("database offline")
    monkeypatch.setattr(main_module, "SessionLocal", lambda: db)
    response = TestClient(main_module.app).get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "detail": "Database unavailable"}
    db.close.assert_called_once()
    assert TestClient(main_module.app).get("/health/live").status_code == 200


def test_lifespan_awaits_worker_shutdown(monkeypatch):
    finished = []
    async def worker():
        try:
            await asyncio.Event().wait()
        finally:
            finished.append(True)
    monkeypatch.setattr(main_module, "email_worker", worker)
    with TestClient(main_module.app):
        pass
    assert finished == [True]


def test_worker_waits_for_inflight_email_before_closing_session(monkeypatch):
    import importlib
    import threading
    worker_module = importlib.import_module("app.workers.email_worker")
    started = threading.Event()
    release = threading.Event()
    session = Mock()
    def process(db):
        started.set()
        assert release.wait(timeout=5)
        assert not db.close.called
    monkeypatch.setattr(worker_module, "SessionLocal", lambda: session)
    monkeypatch.setattr(worker_module, "process_pending_emails", process)

    async def exercise():
        task = asyncio.create_task(worker_module.email_worker())
        assert await asyncio.to_thread(started.wait, 5)
        task.cancel()
        await asyncio.sleep(0)
        assert not session.close.called
        release.set()
        try:
            await task
        except asyncio.CancelledError:
            pass
        else:
            raise AssertionError("Worker cancellation did not propagate")
        session.close.assert_called_once()

    asyncio.run(exercise())
