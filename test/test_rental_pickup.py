from datetime import date, timedelta
import hashlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_current_user
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.book import Book, BookCopy
from app.models.rental import Rental
from app.models.user import User


@pytest.fixture
def client_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False)()
    user = User(id=1, email="reader@example.com", password_hash="hash", role="admin")
    db.add(user)
    db.add(Book(id=1, title="Book", author="Author", genre="Fiction", publication_year=2020, description="Book"))
    db.add_all([BookCopy(id=f"copy-{i}", book_id=1, status="available") for i in range(4)])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    yield TestClient(app), db
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def rent(client, key, body):
    return client.post("/books/1/rentals", headers={"Idempotency-Key": key}, json=body)


def test_old_request_works_with_null_location(client_db):
    client, db = client_db
    response = rent(client, "old", {"rentalPeriodDays": 30})
    assert response.status_code == 201
    assert response.json()["pickupLocation"] is None
    assert db.get(Rental, response.json()["rentalId"]).pickup_location is None
    assert client.get("/me/rentals").json()[0]["pickupLocation"] is None


def test_location_persisted_returned_and_idempotency_normalizes_whitespace(client_db):
    client, db = client_db
    first = rent(client, "key", {"rentalPeriodDays": 30, "pickupLocation": "  Front Desk  "})
    assert first.status_code == 201 and first.json()["pickupLocation"] == "Front Desk"
    assert db.get(Rental, first.json()["rentalId"]).pickup_location == "Front Desk"
    retry = rent(client, "key", {"rentalPeriodDays": 30, "pickupLocation": "Front Desk"})
    assert retry.status_code == 201 and retry.json() == first.json()
    changed = rent(client, "key", {"rentalPeriodDays": 30, "pickupLocation": "Locker 2"})
    assert changed.status_code == 409
    assert rent(client, "key", {"rentalPeriodDays": 30}).status_code == 409
    assert db.query(Rental).count() == 1
    assert client.get("/me/rentals").json()[0]["pickupLocation"] == "Front Desk"
    assert client.get("/admin/rentals/active").json()[0]["pickupLocation"] == "Front Desk"


def test_legacy_hash_replay_and_existing_null_rental(client_db):
    client, db = client_db
    copy = db.get(BookCopy, "copy-0")
    copy.status = "rented"
    old = Rental(user_id=1, book_id=1, book_copy_id=copy.id, start_date=date.today()-timedelta(days=40),
                 due_date=date.today()-timedelta(days=10), status="active", idempotency_key="legacy",
                 request_hash=hashlib.sha256(b"1:30").hexdigest())
    db.add(old)
    db.commit()
    replay = rent(client, "legacy", {"rentalPeriodDays": 30})
    assert replay.status_code == 201 and replay.json()["rentalId"] == old.id
    assert replay.json()["pickupLocation"] is None
    assert rent(client, "legacy", {"rentalPeriodDays": 30, "pickupLocation": "Front Desk"}).status_code == 409
    assert client.get("/me/rentals").json()[0]["pickupLocation"] is None
    assert client.get("/admin/rentals/overdue").json()[0]["pickupLocation"] is None


def test_blank_location_is_null_and_oversized_location_rejected(client_db):
    client, db = client_db
    first = rent(client, "blank", {"rentalPeriodDays": 30, "pickupLocation": "   "})
    assert first.status_code == 201 and first.json()["pickupLocation"] is None
    assert rent(client, "blank", {"rentalPeriodDays": 30}).json() == first.json()
    assert rent(client, "long", {"rentalPeriodDays": 30, "pickupLocation": "x" * 201}).status_code == 400


def test_contract_pickup_location_is_optional_and_additive():
    schema = app.openapi()
    operation = schema["paths"]["/books/{book_id}/rentals"]["post"]
    assert operation["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith("/RentalCreate")
    create = schema["components"]["schemas"]["RentalCreate"]
    response = schema["components"]["schemas"]["RentalResponse"]
    assert "pickupLocation" in create["properties"] and "pickupLocation" not in create.get("required", [])
    assert "pickupLocation" in response["properties"] and "pickupLocation" not in response.get("required", [])
    assert set(response["required"]) == {"rentalId", "bookId", "bookCopyId", "startDate", "dueDate", "status"}


def test_physical_pickup_flow_and_permissions(client_db):
    from app.models.email_outbox import EmailOutbox
    client, db = client_db
    created = rent(client, 'physical', {'rentalPeriodDays': 30, 'pickupLocation': 'Front Desk'})
    assert created.status_code == 201
    data = created.json(); rental_id = data['rentalId']
    assert data['pickupStatus'] == 'awaiting_pickup'
    assert db.get(Rental, rental_id).pickup_status == 'awaiting_pickup'
    assert client.get('/me/rentals').json()[0]['pickupStatus'] == 'awaiting_pickup'
    assert client.get('/admin/rentals/active').json()[0]['pickupStatus'] == 'awaiting_pickup'
    assert 'awaiting pickup' in db.query(EmailOutbox).one().body
    assert 'Front Desk' in db.query(EmailOutbox).one().body
    assert client.post(f'/admin/rentals/{rental_id}/return').status_code == 409
    user = db.get(User, 1); user.role = 'user'; db.commit()
    assert client.post(f'/admin/rentals/{rental_id}/pickup').status_code == 403
    user.role = 'admin'; db.commit()
    result = client.post(f'/admin/rentals/{rental_id}/pickup')
    assert result.status_code == 200 and result.json()['pickupStatus'] == 'picked_up'
    assert result.json()['startDate'] == data['startDate'] and result.json()['dueDate'] == data['dueDate']
    assert client.post(f'/admin/rentals/{rental_id}/pickup').status_code == 409
    assert client.post(f'/admin/rentals/{rental_id}/return').status_code == 200
    assert client.post(f'/admin/rentals/{rental_id}/pickup').status_code == 409
    assert client.post('/admin/rentals/999999/pickup').status_code == 404


def test_cancel_awaiting_pickup_promotes_waiter(client_db):
    from app.models.reservation import Reservation
    client, db = client_db
    data = rent(client, 'cancel-pickup', {'rentalPeriodDays': 30}).json()
    waiter = User(id=2, email='waiter@example.com', password_hash='hash', role='user')
    db.add(waiter); db.add(Reservation(user_id=2, book_id=1, status='waiting')); db.commit()
    assert client.post(f"/admin/rentals/{data['rentalId']}/cancel").status_code == 200
    reservation = db.query(Reservation).one()
    assert reservation.status == 'ready' and reservation.book_copy_id == data['bookCopyId']
    assert db.get(BookCopy, data['bookCopyId']).status == 'reserved'
    assert client.post(f"/admin/rentals/{data['rentalId']}/pickup").status_code == 409


def test_pickup_status_migration_backfills_existing_rows():
    import importlib.util
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import text
    path = Path(__file__).resolve().parents[1] / 'migrations/versions/f23d49ac7710_add_rental_pickup_status.py'
    spec = importlib.util.spec_from_file_location('pickup_migration', path)
    migration = importlib.util.module_from_spec(spec); spec.loader.exec_module(migration)
    engine = create_engine('sqlite://')
    with engine.begin() as connection:
        connection.execute(text('CREATE TABLE rentals (id INTEGER PRIMARY KEY, status VARCHAR(50))'))
        connection.execute(text("INSERT INTO rentals VALUES (1, 'active'), (2, 'returned'), (3, 'cancelled_by_admin')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        assert connection.execute(text('SELECT pickup_status FROM rentals ORDER BY id')).scalars().all() == ['picked_up'] * 3
        connection.execute(text("INSERT INTO rentals (id, status) VALUES (4, 'active')"))
        assert connection.execute(text('SELECT pickup_status FROM rentals WHERE id=4')).scalar_one() == 'awaiting_pickup'
    engine.dispose()
