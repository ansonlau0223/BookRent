"""Run only against an explicitly configured disposable PostgreSQL test database."""
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import uuid4

import pytest
from fastapi import Header
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.api.dependencies import get_current_user
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.book import Book, BookCopy
from app.models.rental import Rental
from app.models.reservation import Reservation
from app.models.user import User

TEST_URL = os.environ.get("BOOKRENT_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_URL, reason="Set BOOKRENT_TEST_DATABASE_URL for disposable PostgreSQL integration tests")


@pytest.fixture
def system():
    url = make_url(TEST_URL)
    if url.get_backend_name() != "postgresql" or url.database != "bookrent_test":
        pytest.fail("BOOKRENT_TEST_DATABASE_URL must point to a dedicated PostgreSQL database named bookrent_test")
    schema = "bookrent_test_" + uuid4().hex
    admin_engine = create_engine(url)
    with admin_engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    try:
        Base.metadata.create_all(engine)
        sessions = sessionmaker(bind=engine, autoflush=False)
        with sessions() as db:
            db.add_all([
                User(id=i, email=f"user{i}@example.com", password_hash="hash", role="admin" if i == 4 else "user")
                for i in range(1, 5)
            ])
            db.add_all([
                Book(id=i, title=f"Book {i}", author="Author", genre="Fiction", publication_year=2020, description="Book")
                for i in (1, 2)
            ])
            db.commit()
        def override_db():
            with sessions() as db:
                yield db
        def override_user(x_test_user: int = Header()):
            return User(id=x_test_user, email=f"user{x_test_user}@example.com", password_hash="hash", role="admin" if x_test_user == 4 else "user")
        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = override_user
        yield engine, sessions
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin_engine.dispose()


def parallel_requests(engine, requests, match="book_lock"):
    """Meet immediately before both transactions execute the contended SQL."""
    barrier = threading.Barrier(2, timeout=15)
    seen = threading.local()
    def before_execute(conn, cursor, statement, params, context, executemany):
        sql = " ".join(statement.lower().split())
        matched = ("from books" in sql and "for update" in sql) if match == "book_lock" else sql.startswith("insert into rentals")
        if matched and not getattr(seen, "met", False):
            seen.met = True
            barrier.wait()
    event.listen(engine, "before_cursor_execute", before_execute)
    try:
        # Avoid app lifespan/worker: each request gets a real independent DB session.
        def request_without_lifespan(item):
            method, path, user, body, key = item
            headers = {"X-Test-User": str(user)}
            if key is not None:
                headers["Idempotency-Key"] = key
            return TestClient(app).request(method, path, headers=headers, json=body)
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(request_without_lifespan, requests))
    finally:
        event.remove(engine, "before_cursor_execute", before_execute)


def rental_request(user, key, book=1):
    return ("POST", f"/books/{book}/rentals", user, {"rentalPeriodDays": 30}, key)


def test_contended_rentals_allocate_only_one_copy(system):
    engine, sessions = system
    with sessions.begin() as db:
        db.add(BookCopy(id="only", book_id=1, status="available"))
    responses = parallel_requests(engine, [rental_request(1, "a"), rental_request(2, "b")])
    assert sorted(r.status_code for r in responses) == [201, 409]
    with sessions() as db:
        assert db.query(Rental).filter_by(status="active").count() == 1
        assert db.get(BookCopy, "only").status == "rented"


def test_concurrent_reservations_keep_fifo_positions(system):
    engine, sessions = system
    requests = [("POST", "/books/1/reservations", i, None, None) for i in (1, 2)]
    responses = parallel_requests(engine, requests)
    assert [r.status_code for r in responses] == [201, 201]
    by_id = sorted((r.json()["reservationId"], r.json()["queuePosition"]) for r in responses)
    assert [position for _, position in by_id] == [1, 2]
    with sessions() as db:
        rows = db.query(Reservation).order_by(Reservation.id).all()
        assert [r.id for r in rows] == [item[0] for item in by_id]
        assert {r.user_id for r in rows} == {1, 2}
        assert all(r.status == "waiting" and r.book_copy_id is None for r in rows)


def test_overlapping_returns_promote_first_waiter_once(system):
    engine, sessions = system
    with sessions.begin() as db:
        db.add(BookCopy(id="copy", book_id=1, status="rented"))
        db.flush()
        db.add(Rental(id=1, user_id=1, book_id=1, book_copy_id="copy", status="active", pickup_status="picked_up", start_date=date.today(), due_date=date.today()))
        db.add_all([Reservation(id=1, user_id=2, book_id=1, status="waiting"), Reservation(id=2, user_id=3, book_id=1, status="waiting")])
    requests = [("POST", "/admin/rentals/1/return", 4, None, None)] * 2
    responses = parallel_requests(engine, requests)
    assert sorted(r.status_code for r in responses) == [200, 409]
    with sessions() as db:
        first, second = db.get(Reservation, 1), db.get(Reservation, 2)
        assert (first.status, first.book_copy_id, second.status, second.book_copy_id) == ("ready", "copy", "waiting", None)
        assert db.get(BookCopy, "copy").status == "reserved"
        assert db.query(Reservation).filter_by(status="ready", book_copy_id="copy").count() == 1


def test_ready_copy_only_available_to_its_reservation_owner(system):
    engine, sessions = system
    with sessions.begin() as db:
        db.add(BookCopy(id="reserved", book_id=1, status="reserved"))
        db.flush()
        db.add(Reservation(id=1, user_id=1, book_id=1, book_copy_id="reserved", status="ready"))
    owner, stranger = parallel_requests(engine, [rental_request(1, "owner"), rental_request(2, "stranger")])
    assert owner.status_code == 201 and owner.json()["bookCopyId"] == "reserved"
    assert stranger.status_code == 409
    with sessions() as db:
        assert db.get(Reservation, 1).status == "fulfilled"
        assert db.query(Rental).filter_by(book_copy_id="reserved").count() == 1


def test_same_user_key_and_body_replay_under_contention(system):
    engine, sessions = system
    with sessions.begin() as db:
        db.add_all([BookCopy(id="a", book_id=1, status="available"), BookCopy(id="b", book_id=1, status="available")])
    responses = parallel_requests(engine, [rental_request(1, "same"), rental_request(1, "same")])
    assert [r.status_code for r in responses] == [201, 201]
    assert responses[0].json() == responses[1].json()
    with sessions() as db:
        assert db.query(Rental).count() == 1
        assert db.query(BookCopy).filter_by(status="rented").count() == 1


def test_same_user_key_across_books_returns_conflict_without_losing_copy(system):
    engine, sessions = system
    with sessions.begin() as db:
        db.add_all([BookCopy(id="a", book_id=1, status="available"), BookCopy(id="b", book_id=2, status="available")])
    responses = parallel_requests(engine, [rental_request(1, "same", 1), rental_request(1, "same", 2)], match="rental_insert")
    assert sorted(r.status_code for r in responses) == [201, 409]
    with sessions() as db:
        assert db.query(Rental).count() == 1
        assert db.query(BookCopy).filter_by(status="rented").count() == 1
        assert db.query(BookCopy).filter_by(status="available").count() == 1
