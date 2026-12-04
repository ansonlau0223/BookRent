from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.admin import retry_failed_email
from app.models.email_outbox import EmailOutbox
from app.models.user import User
from app.services import email_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    EmailOutbox.__table__.create(engine)
    session = sessionmaker(bind=engine, autoflush=False)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture(autouse=True)
def email_settings(monkeypatch):
    monkeypatch.setattr(email_service.settings, "brevo_api_key", "test-key")
    monkeypatch.setattr(email_service.settings, "brevo_sender_email", "sender@example.com")


def make_job(db, status="pending", retry_count=0, next_attempt_at=None):
    job = EmailOutbox(
        recipient="reader@example.com", subject="Test", body="Test body",
        status=status, retry_count=retry_count, next_attempt_at=next_attempt_at
    )
    db.add(job)
    db.commit()
    return job


def utc(value):
    # SQLite discards timezone metadata; PostgreSQL preserves it.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def test_failure_backoff_then_permanent_failure(db, monkeypatch, caplog):
    job = make_job(db)
    post = Mock(side_effect=httpx.ConnectError("unavailable"))
    monkeypatch.setattr(email_service.httpx, "post", post)
    for count, seconds in [(1, 30), (2, 60), (3, None)]:
        before = datetime.now(timezone.utc)
        with pytest.raises(httpx.ConnectError, match="unavailable"):
            email_service.send_email_job(db, job)
        after = datetime.now(timezone.utc)
        assert job.retry_count == count
        if seconds is not None:
            assert job.status == "pending"
            assert before + timedelta(seconds=seconds) <= utc(job.next_attempt_at) <= after + timedelta(seconds=seconds)
        else:
            assert job.status == "failed"
            assert job.next_attempt_at is None
    assert post.call_count == 3
    assert "permanently failed" in caplog.text


def test_worker_processes_due_and_unscheduled_but_not_future_jobs(db, monkeypatch):
    now = datetime.now(timezone.utc)
    future = make_job(db, next_attempt_at=now + timedelta(minutes=5))
    due = make_job(db, next_attempt_at=now - timedelta(seconds=1))
    immediate = make_job(db)
    response = Mock()
    post = Mock(return_value=response)
    monkeypatch.setattr(email_service.httpx, "post", post)
    email_service.process_pending_emails(db)
    assert future.status == "pending" and utc(future.next_attempt_at) > now
    assert due.status == "sent" and due.next_attempt_at is None
    assert immediate.status == "sent" and immediate.next_attempt_at is None
    assert post.call_count == 2


def test_success_clears_scheduled_time(db, monkeypatch):
    job = make_job(db, retry_count=1, next_attempt_at=datetime.now(timezone.utc))
    response = Mock()
    post = Mock(return_value=response)
    monkeypatch.setattr(email_service.httpx, "post", post)
    email_service.send_email_job(db, job)
    assert job.status == "sent" and job.next_attempt_at is None
    response.raise_for_status.assert_called_once()
    post.assert_called_once()
    assert post.call_args.kwargs["json"]["textContent"] == "Test body"
    assert "htmlContent" not in post.call_args.kwargs["json"]


def test_admin_retry_resets_and_sends_failed_job_immediately(db, monkeypatch):
    job = make_job(db, status="failed", retry_count=3, next_attempt_at=datetime.now(timezone.utc) + timedelta(days=1))
    post = Mock(return_value=Mock())
    monkeypatch.setattr(email_service.httpx, "post", post)
    admin = User(id=1, email="admin@example.com", password_hash="hash", role="admin")
    result = retry_failed_email(job_id=job.id, current_admin=admin, db=db)
    assert result["status"] == "sent" and result["retryCount"] == 0
    assert job.next_attempt_at is None
    post.assert_called_once()


def test_failed_admin_retry_schedules_first_backoff(db, monkeypatch):
    job = make_job(db, status="failed", retry_count=3)
    monkeypatch.setattr(email_service.httpx, "post", Mock(side_effect=httpx.ConnectError("unavailable")))
    admin = User(id=1, email="admin@example.com", password_hash="hash", role="admin")
    before = datetime.now(timezone.utc)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        retry_failed_email(job_id=job.id, current_admin=admin, db=db)
    assert error.value.status_code == 502
    assert job.retry_count == 1 and job.status == "pending"
    assert utc(job.next_attempt_at) >= before + timedelta(seconds=30)


def test_failed_delivery_does_not_block_other_due_jobs(db, monkeypatch):
    first = make_job(db)
    second = make_job(db)
    post = Mock(side_effect=[httpx.ConnectError("unavailable"), Mock()])
    monkeypatch.setattr(email_service.httpx, "post", post)
    email_service.process_pending_emails(db)
    assert first.status == "pending" and first.retry_count == 1
    assert utc(first.next_attempt_at) > datetime.now(timezone.utc)
    assert second.status == "sent"
    assert post.call_count == 2


def test_brevo_idempotency_key_is_stable_per_job(db, monkeypatch):
    from uuid import UUID
    first = make_job(db)
    second = make_job(db)
    post = Mock(side_effect=[httpx.ConnectError("ambiguous"), Mock(), Mock()])
    monkeypatch.setattr(email_service.httpx, "post", post)
    with pytest.raises(httpx.ConnectError):
        email_service.send_email_job(db, first)
    email_service.send_email_job(db, first)
    email_service.send_email_job(db, second)
    keys = [call.kwargs["json"]["headers"]["idempotencyKey"] for call in post.call_args_list]
    assert keys[0] == keys[1] and keys[0] != keys[2]
    UUID(keys[0])


def test_email_services_reject_nonfailed_jobs(db):
    from fastapi import HTTPException
    job = make_job(db)
    for action in (email_service.retry_failed_email_job, email_service.mark_email_manually_sent):
        with pytest.raises(HTTPException) as error:
            action(db, job.id)
        assert error.value.status_code == 409


def test_email_service_marks_failed_job_manually_sent(db):
    job = make_job(db, status="failed", retry_count=3)
    result = email_service.mark_email_manually_sent(db, job.id)
    assert result == {"id": job.id, "status": "sent_manually", "retryCount": 3}
