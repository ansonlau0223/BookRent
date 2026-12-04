import hashlib
import importlib.util
from html import escape
from html.parser import HTMLParser
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.email_outbox import EmailOutbox
from app.models.user import User
from app.services import user_service
from app.services import email_service
from app.core.verification import render_verification_body, render_verification_html, verification_marker


@pytest.fixture
def context():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app) as client:
        yield client, session
    app.dependency_overrides.clear()
    session.close()
    engine.dispose()


def extract_token(job):
    link = next(line for line in render_verification_body(job.body).splitlines() if line.startswith("http"))
    return parse_qs(urlsplit(link).fragment)["token"][0]


def test_registration_verification_and_login(context):
    client, db = context
    credentials = {"email": "reader@example.com", "password": "test-password"}
    response = client.post("/auth/register", json=credentials)
    assert response.status_code == 201
    user = db.query(User).one()
    job = db.query(EmailOutbox).one()
    token = extract_token(job)
    assert not user.email_verified
    assert user.email_verification_token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert token != user.email_verification_token_hash
    assert token not in job.body
    assert token not in response.text
    assert (job.status, job.retry_count, job.next_attempt_at) == ("pending", 0, None)
    assert client.post("/auth/login", json=credentials).status_code == 403
    verified = client.post("/auth/verify-email", json={"token": token})
    assert verified.status_code == 200 and token not in verified.text
    assert user.email_verified and user.email_verification_token_hash is None
    assert user.email_verification_expires_at is None
    assert client.post("/auth/login", json=credentials).status_code == 200
    assert client.post("/auth/verify-email", json={"token": token}).status_code == 400


def test_invalid_expired_resend_and_generic_response(context):
    client, db = context
    email = "reader@example.com"
    client.post("/auth/register", json={"email": email, "password": "test-password"})
    user = db.query(User).one()
    old_token = extract_token(db.query(EmailOutbox).one())
    assert client.post("/auth/verify-email", json={"token": "invalid"}).status_code == 400
    user.email_verification_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    assert "expired" in client.post("/auth/verify-email", json={"token": old_token}).json()["detail"].lower()
    response = client.post("/auth/resend-verification", json={"email": email})
    new_token = extract_token(db.query(EmailOutbox).order_by(EmailOutbox.id.desc()).first())
    assert new_token != old_token and db.query(EmailOutbox).count() == 2
    assert client.post("/auth/verify-email", json={"token": old_token}).status_code == 400
    assert client.post("/auth/verify-email", json={"token": new_token}).status_code == 200
    assert client.post("/auth/resend-verification", json={"email": email}).json() == response.json()
    assert client.post("/auth/resend-verification", json={"email": "unknown@example.com"}).json() == response.json()
    assert db.query(EmailOutbox).count() == 2


def test_registration_rolls_back_when_outbox_fails(context, monkeypatch):
    _, db = context
    def fail(db, user):
        raise RuntimeError("outbox unavailable")
    monkeypatch.setattr(user_service, "queue_verification", fail)
    with pytest.raises(RuntimeError):
        user_service.create_user(db, "reader@example.com", "test-password")
    assert db.query(User).count() == 0


def test_worker_renders_verification_link_only_for_delivery(context, monkeypatch):
    client, db = context
    client.post("/auth/register", json={"email": "reader@example.com", "password": "test-password"})
    job = db.query(EmailOutbox).one()
    token = extract_token(job)
    sent = {}
    class Response:
        def raise_for_status(self):
            pass
    def post(url, **kwargs):
        sent.update(kwargs["json"])
        return Response()
    monkeypatch.setattr(email_service.settings, "brevo_api_key", "test-key")
    monkeypatch.setattr(email_service.settings, "brevo_sender_email", "sender@example.com")
    monkeypatch.setattr(email_service.httpx, "post", post)
    email_service.send_email_job(db, job)
    assert token in sent["textContent"]
    url = next(line for line in sent["textContent"].splitlines() if line.startswith("http"))
    class Links(HTMLParser):
        def __init__(self):
            super().__init__()
            self.hrefs = []
        def handle_starttag(self, tag, attrs):
            if tag == "a":
                self.hrefs.append(dict(attrs).get("href"))
    links = Links()
    links.feed(sent["htmlContent"])
    assert links.hrefs == [url]
    assert "Verify Email" in sent["htmlContent"] and escape(url) in sent["htmlContent"]
    assert token not in job.body
    assert job.status == "sent"


def test_resend_job_has_html_and_escapes_url(context, monkeypatch):
    client, db = context
    email = "reader@example.com"
    client.post("/auth/register", json={"email": email, "password": "test-password"})
    user = db.query(User).one()
    user.email_verification_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    client.post("/auth/resend-verification", json={"email": email})
    job = db.query(EmailOutbox).order_by(EmailOutbox.id.desc()).first()
    assert "Verify Email</a>" in render_verification_html(job.body)
    marker = verification_marker("a" * 43)
    html = render_verification_html('https://example.com/verify?test=1&value="quoted"#token=' + marker)
    assert '&amp;' in html and '&quot;quoted&quot;' in html


def test_migration_preserves_users_and_defaults_new_users_unverified():
    path = Path("migrations/versions/a8c713e5d942_add_email_verification.py")
    spec = importlib.util.spec_from_file_location("email_verification_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT)"))
        connection.execute(text("INSERT INTO users (id, email) VALUES (1, 'old@example.com')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        assert {"email_verified", "email_verification_token_hash", "email_verification_expires_at"} <= {
            col["name"] for col in inspect(connection).get_columns("users")
        }
        connection.execute(text("INSERT INTO users (id, email) VALUES (2, 'new@example.com')"))
        assert connection.execute(text("SELECT id, email_verified FROM users ORDER BY id")).all() == [(1, 1), (2, 0)]
    engine.dispose()
