from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app  # Registers all model tables.
from app.db.base import Base
from app.models.book import Book, BookCopy
from app.models.email_outbox import EmailOutbox
from app.models.rental import Rental
from app.models.reservation import Reservation
from app.models.user import User
from app.services.rental_service import confirm_pickup, create_rental, return_rental
from app.services.reservation_service import cancel_reservation, create_reservation


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False)()
    session.add(Book(id=1, title="Book", author="Author", genre="Fiction", publication_year=2020, description="Book"))
    session.add_all([User(id=i, email=f"user{i}@example.com", password_hash="hash", role="user") for i in range(1, 5)])
    session.commit()
    yield session
    session.close()
    engine.dispose()


def copy(db, copy_id, status):
    item = BookCopy(id=copy_id, book_id=1, status=status)
    db.add(item)
    db.commit()
    return item


def reservation(db, user_id, status="waiting", copy_id=None):
    item = Reservation(user_id=user_id, book_id=1, status=status, book_copy_id=copy_id)
    db.add(item)
    db.commit()
    return item


def rental(db, user_id, copy_id):
    item = Rental(user_id=user_id, book_id=1, book_copy_id=copy_id, status="active", start_date=date.today(), due_date=date.today())
    db.add(item)
    db.commit()
    return item


def test_return_promotes_first_waiting_reservation_and_links_exact_copy(db):
    copy(db, "copy-a", "rented")
    loan = rental(db, 1, "copy-a")
    first = reservation(db, 2)
    second = reservation(db, 3)
    confirm_pickup(db, loan.id)
    result = return_rental(db, loan.id)
    assert (first.status, first.book_copy_id, second.status) == ("ready", "copy-a", "waiting")
    assert db.get(BookCopy, "copy-a").status == "reserved"
    assert result["reservationReady"] == first.id
    assert {job.subject for job in db.query(EmailOutbox).all()} == {"Your reserved book is ready", "BookRent return confirmation"}


def test_each_ready_user_rents_their_own_copy_even_with_available_copies(db):
    copy(db, "a", "reserved")
    copy(db, "b", "reserved")
    copy(db, "c", "available")
    first = reservation(db, 1, "ready", "a")
    second = reservation(db, 2, "ready", "b")
    result = create_rental(db, 2, 1, 30, "key-2")
    assert result["bookCopyId"] == "b"
    assert second.status == "fulfilled" and second.book_copy_id == "b"
    assert first.status == "ready" and db.get(BookCopy, "a").status == "reserved"
    assert db.get(BookCopy, "c").status == "available"


def test_another_user_cannot_rent_reserved_copy(db):
    copy(db, "a", "reserved")
    reservation(db, 1, "ready", "a")
    with pytest.raises(HTTPException) as exc:
        create_rental(db, 2, 1, 30, "key")
    assert exc.value.status_code == 409
    assert db.get(BookCopy, "a").status == "reserved"


def test_cancel_ready_promotes_next_waiting_with_same_copy(db):
    copy(db, "a", "reserved")
    ready = reservation(db, 1, "ready", "a")
    waiting = reservation(db, 2)
    later = reservation(db, 3)
    cancel_reservation(db, 1, ready.id)
    assert (ready.status, ready.book_copy_id) == ("cancelled", None)
    assert (waiting.status, waiting.book_copy_id, later.status) == ("ready", "a", "waiting")
    assert db.get(BookCopy, "a").status == "reserved"
    assert db.query(EmailOutbox).filter_by(recipient="user2@example.com", subject="Your reserved book is ready").count() == 1


def test_cancel_ready_releases_copy_without_waiters(db):
    copy(db, "a", "reserved")
    ready = reservation(db, 1, "ready", "a")
    cancel_reservation(db, 1, ready.id)
    assert ready.status == "cancelled" and ready.book_copy_id is None
    assert db.get(BookCopy, "a").status == "available"


@pytest.mark.parametrize("status", ["waiting", "ready"])
def test_duplicate_active_reservation_rejected(db, status):
    copy(db, "a", "reserved" if status == "ready" else "rented")
    reservation(db, 1, status, "a" if status == "ready" else None)
    with pytest.raises(HTTPException) as exc:
        create_reservation(db, 1, 1)
    assert exc.value.status_code == 409
    assert db.query(Reservation).count() == 1


def test_admin_cancel_rental_promotes_waiter_and_queues_both_emails(db):
    copy(db, "a", "rented")
    loan = rental(db, 1, "a")
    waiting = reservation(db, 2)
    return_rental(db, loan.id, admin_cancel=True)
    assert loan.status == "cancelled_by_admin"
    assert (waiting.status, waiting.book_copy_id) == ("ready", "a")
    assert {job.subject for job in db.query(EmailOutbox).all()} == {"Your reserved book is ready", "BookRent rental cancelled"}


def test_admin_cancel_ready_promotes_waiter(db):
    copy(db, "a", "reserved")
    ready = reservation(db, 1, "ready", "a")
    waiting = reservation(db, 2)
    cancel_reservation(db, 4, ready.id, admin=True)
    assert ready.status == "cancelled_by_admin"
    assert (waiting.status, waiting.book_copy_id) == ("ready", "a")


def test_cancel_waiting_leaves_copy_untouched(db):
    copy(db, "a", "rented")
    waiting = reservation(db, 1)
    cancel_reservation(db, 1, waiting.id)
    assert waiting.status == "cancelled" and waiting.book_copy_id is None
    assert db.get(BookCopy, "a").status == "rented"


def test_return_rolls_back_promotion_when_notification_fails(db, monkeypatch):
    copy(db, "a", "rented")
    loan = rental(db, 1, "a")
    waiting = reservation(db, 2)
    original_add = db.add

    def fail_confirmation(item, *args, **kwargs):
        if isinstance(item, EmailOutbox) and item.subject == "BookRent return confirmation":
            raise RuntimeError("outbox unavailable")
        return original_add(item, *args, **kwargs)

    confirm_pickup(db, loan.id)
    monkeypatch.setattr(db, "add", fail_confirmation)
    with pytest.raises(RuntimeError, match="outbox unavailable"):
        return_rental(db, loan.id)
    assert loan.status == "active"
    assert waiting.status == "waiting" and waiting.book_copy_id is None
    assert db.get(BookCopy, "a").status == "rented"
    assert db.query(EmailOutbox).count() == 0


def test_migration_pairs_legacy_ready_records(monkeypatch):
    import importlib.util
    from pathlib import Path
    from sqlalchemy import text

    path = Path("migrations/versions/a471c2d81ef0_link_reservations_to_copies.py")
    spec = importlib.util.spec_from_file_location("reservation_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE reservations (id INTEGER, book_id INTEGER, status TEXT)"))
        connection.execute(text("CREATE TABLE book_copies (id TEXT, book_id INTEGER, status TEXT)"))
        connection.execute(text("INSERT INTO reservations VALUES (1, 1, 'ready'), (2, 1, 'ready')"))
        connection.execute(text("INSERT INTO book_copies VALUES ('b', 1, 'reserved'), ('a', 1, 'reserved')"))

        class Operations:
            def add_column(self, table, column):
                connection.execute(text("ALTER TABLE reservations ADD COLUMN book_copy_id VARCHAR(50)"))

            def create_foreign_key(self, *args):
                pass  # SQLite cannot add a foreign key to an existing table.

            def get_bind(self):
                return connection

        monkeypatch.setattr(migration, "op", Operations())
        migration.upgrade()
        rows = connection.execute(text("SELECT id, book_copy_id FROM reservations ORDER BY id")).all()
        assert rows == [(1, "a"), (2, "b")]
    engine.dispose()


def test_ready_reservation_rents_exact_copy_with_pickup_state(db):
    copy(db, 'only-copy', 'reserved')
    ready = reservation(db, 2, 'ready', 'only-copy')
    result = create_rental(db, 2, 1, 30, 'ready-ux')
    assert result['bookCopyId'] == 'only-copy'
    assert result['status'] == 'active' and result['pickupStatus'] == 'awaiting_pickup'
    assert ready.status == 'fulfilled'
    loan = db.query(Rental).filter_by(id=result['rentalId']).one()
    assert loan.book_copy_id == 'only-copy' and loan.pickup_status == 'awaiting_pickup'
