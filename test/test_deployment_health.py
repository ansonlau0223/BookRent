import asyncio
from unittest.mock import Mock

from fastapi.testclient import TestClient

import app.main as main_module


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
