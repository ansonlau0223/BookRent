from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_current_user
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.book import Book, BookCopy
from app.models.rental import Rental
from app.models.reservation import Reservation
from app.models.tag import Tag
from app.models.user import User


@pytest.fixture
def client_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False)()
    admin = User(id=1, email="admin@example.com", password_hash="hash", role="admin")
    user = User(id=2, email="user@example.com", password_hash="hash", role="user")
    db.add_all([admin, user])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: admin
    client = TestClient(app)
    yield client, db, user
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


BOOK = {"title": "Distributed Systems", "author": "Author", "genre": "Computing",
        "publicationYear": 2020, "description": "A book.", "tags": ["systems", "systems"]}


def test_normal_user_cannot_access_admin_catalog_endpoints(client_db):
    client, db, user = client_db
    app.dependency_overrides[get_current_user] = lambda: user
    for method, path, body in [
        ("GET", "/admin/books", None), ("POST", "/admin/books", BOOK),
        ("PUT", "/admin/books/1", {"title": "New"}),
        ("POST", "/admin/books/1/copies", None), ("DELETE", "/admin/book-copies/a", None)
    ]:
        assert client.request(method, path, json=body).status_code == 403


def test_create_update_books_reuse_tags_and_validate(client_db):
    client, db, _ = client_db
    response = client.post("/admin/books", json=BOOK)
    assert response.status_code == 201
    first = response.json()["id"]
    response = client.post("/admin/books", json={**BOOK, "title": "Second"})
    assert response.status_code == 201
    second = response.json()["id"]
    assert db.query(Tag).filter_by(name="systems").count() == 1
    assert len(db.get(Book, first).tags) == 1
    response = client.put(f"/admin/books/{second}", json={"title": "Updated", "tags": ["systems", "new", "new"]})
    assert response.status_code == 200
    assert db.get(Book, second).title == "Updated"
    assert {tag.name for tag in db.get(Book, second).tags} == {"systems", "new"}
    assert db.query(Tag).count() == 2
    assert client.put("/admin/books/999", json={"title": "Missing"}).status_code == 404
    assert client.post("/admin/books", json={**BOOK, "title": "   "}).status_code == 400


def test_copy_creation_retirement_and_history(client_db):
    client, db, _ = client_db
    book_id = client.post("/admin/books", json=BOOK).json()["id"]
    first = client.post(f"/admin/books/{book_id}/copies")
    second = client.post(f"/admin/books/{book_id}/copies")
    assert first.status_code == second.status_code == 201
    copy_id, other_id = first.json()["bookCopyId"], second.json()["bookCopyId"]
    assert copy_id != other_id and first.json()["status"] == "available"
    db.add(Rental(user_id=2, book_id=book_id, book_copy_id=copy_id,
                  start_date=date.today(), due_date=date.today(), status="returned"))
    db.add(Reservation(user_id=2, book_id=book_id, book_copy_id=copy_id, status="fulfilled"))
    db.commit()
    result = client.delete(f"/admin/book-copies/{copy_id}")
    assert result.status_code == 200 and result.json()["status"] == "retired"
    assert db.get(BookCopy, copy_id).status == "retired"
    assert db.query(Rental).filter_by(book_copy_id=copy_id).count() == 1
    assert db.query(Reservation).filter_by(book_copy_id=copy_id).count() == 1
    catalog = client.get("/admin/books").json()[0]
    assert (catalog["totalCopies"], catalog["availableCopies"]) == (1, 1)
    assert client.delete("/admin/book-copies/not-found").status_code == 404
    assert client.delete(f"/admin/book-copies/{copy_id}").status_code == 409


@pytest.mark.parametrize("status", ["rented", "reserved"])
def test_busy_copy_cannot_be_retired(client_db, status):
    client, db, _ = client_db
    book_id = client.post("/admin/books", json=BOOK).json()["id"]
    copy_id = client.post(f"/admin/books/{book_id}/copies").json()["bookCopyId"]
    copy = db.get(BookCopy, copy_id)
    copy.status = status
    db.commit()
    assert client.delete(f"/admin/book-copies/{copy_id}").status_code == 409
    assert db.get(BookCopy, copy_id).status == status


def test_retired_copy_is_not_rentable_and_metadata_edit_keeps_copies(client_db):
    client, db, _ = client_db
    book_id = client.post("/admin/books", json=BOOK).json()["id"]
    copy_id = client.post(f"/admin/books/{book_id}/copies").json()["bookCopyId"]
    assert client.put(f"/admin/books/{book_id}", json={"author": "New author"}).status_code == 200
    assert db.get(BookCopy, copy_id).status == "available"
    assert client.delete(f"/admin/book-copies/{copy_id}").status_code == 200
    from fastapi import HTTPException
    from app.services.rental_service import create_rental
    with pytest.raises(HTTPException) as error:
        create_rental(db, 2, book_id, 30, "rent-retired")
    assert error.value.status_code == 409
    assert client.get("/admin/books").json()[0]["availableCopies"] == 0


def test_rule_based_assistant_excludes_admin_guidance():
    from app.ai.rule_based_provider import RuleBasedProvider
    from app.schemas.ai_search import AIPageContext
    provider = RuleBasedProvider()
    for role in ("admin", "user"):
        context = AIPageContext(loggedIn=True, visibleTargets=[], role=role)
        for query in ("Where do admins manage books?", "How do I add a book?", "How do I add another copy?"):
            guidance = provider.handle_message(query, page_context=context)
            assert guidance.page is None and guidance.target is None
            assert "user-facing" in guidance.message


def test_unused_available_copy_can_be_retired(client_db):
    client, db, _ = client_db
    book_id = client.post("/admin/books", json=BOOK).json()["id"]
    copy_id = client.post(f"/admin/books/{book_id}/copies").json()["bookCopyId"]
    result = client.delete(f"/admin/book-copies/{copy_id}")
    assert result.status_code == 200
    assert result.json()["status"] == "retired"
    assert db.get(BookCopy, copy_id).status == "retired"


def test_failed_book_creation_rolls_back(client_db, monkeypatch):
    from app.services import admin_catalog_service
    from app.schemas.admin_book import AdminBookCreate
    _, db, _ = client_db
    def fail_tags(db, names):
        raise RuntimeError("tag write failed")
    monkeypatch.setattr(admin_catalog_service, "resolve_tags", fail_tags)
    with pytest.raises(RuntimeError, match="tag write failed"):
        admin_catalog_service.create_book(db, AdminBookCreate(**BOOK))
    assert db.query(Book).count() == 0


def test_admin_tags_and_case_insensitive_reuse(client_db):
    client, db, user = client_db
    db.add(Tag(name="Python"))
    db.commit()
    first = client.post("/admin/books", json={**BOOK, "tags": [" python ", "PYTHON", "New Tag"]})
    assert first.status_code == 201
    second = client.post("/admin/books", json={**BOOK, "title": "Second", "tags": [" NEW TAG "]})
    assert second.status_code == 201
    assert {tag.name for tag in db.query(Tag).all()} == {"Python", "new tag"}
    assert len(db.get(Book, first.json()["id"]).tags) == 2
    assert sorted(client.get("/admin/tags").json(), key=str.lower) == ["new tag", "Python"]
    app.dependency_overrides[get_current_user] = lambda: user
    assert client.get("/admin/tags").status_code == 403


def test_manual_resolution_and_queue_counts(client_db, monkeypatch):
    from app.models.email_outbox import EmailOutbox
    from unittest.mock import Mock
    from app.services import email_service
    client, db, user = client_db
    job = EmailOutbox(recipient="reader@example.com", subject="Notice", body="Private", status="failed", retry_count=3)
    db.add(job); db.commit()
    monkeypatch.setattr(email_service.httpx, "post", Mock(side_effect=AssertionError("Must not send email")))
    assert client.get("/admin/failed-emails").json()[0]["id"] == job.id
    assert client.get("/admin/dashboard").json()["failedEmails"] == 1
    result = client.post(f"/admin/failed-emails/{job.id}/mark-manually-sent")
    assert result.status_code == 200
    assert result.json() == {"id": job.id, "status": "sent_manually", "retryCount": 3}
    assert db.get(EmailOutbox, job.id).next_attempt_at is None
    assert client.get("/admin/failed-emails").json() == []
    assert client.get("/admin/dashboard").json()["failedEmails"] == 0
    assert client.post(f"/admin/failed-emails/{job.id}/mark-manually-sent").status_code == 409
    pending = EmailOutbox(recipient="reader@example.com", subject="Pending", body="Private", status="pending", retry_count=0)
    sent = EmailOutbox(recipient="reader@example.com", subject="Sent", body="Private", status="sent", retry_count=0)
    db.add_all([pending, sent]); db.commit()
    for record in (pending, sent):
        assert client.post(f"/admin/failed-emails/{record.id}/mark-manually-sent").status_code == 409
    app.dependency_overrides[get_current_user] = lambda: user
    assert client.post(f"/admin/failed-emails/{job.id}/mark-manually-sent").status_code == 403
    assert client.post(f"/admin/failed-emails/{job.id}/retry").status_code == 403


def test_catalog_filter_combinations_and_sort_options(client_db):
    from app.models.review import Review
    client, db, _ = client_db
    beginner, advanced = Tag(name="beginner"), Tag(name="advanced")
    books = [
        Book(id=1, title="Alpha", author="A", genre="Computing", publication_year=2020, description="keyword", tags=[beginner]),
        Book(id=2, title="Beta", author="B", genre="Computing", publication_year=2024, description="keyword", tags=[advanced]),
        Book(id=3, title="Gamma", author="C", genre="Fiction", publication_year=2010, description="story", tags=[beginner]),
    ]
    db.add_all(books); db.flush()
    db.add_all([BookCopy(id="a", book_id=1, status="available"), BookCopy(id="b", book_id=1, status="available"), BookCopy(id="c", book_id=2, status="rented"), BookCopy(id="d", book_id=3, status="available"), Review(user_id=1, book_id=1, rating=4), Review(user_id=1, book_id=2, rating=5), Review(user_id=1, book_id=3, rating=3)])
    db.commit()
    def ids(params):
        response = client.get("/books", params=params)
        assert response.status_code == 200
        return [book["id"] for book in response.json()]
    assert ids({"search": "story"}) == [3]
    assert ids({"genre": "Computing"}) == [1, 2]
    assert ids({"tag": "beginner"}) == [1, 3]
    assert ids({"available": "false"}) == [2]
    assert ids({"minYear": 2021}) == [2]
    assert ids({"minRating": 4}) == [1, 2]
    assert ids({"search": "keyword", "genre": "Computing", "tag": "beginner", "available": "true", "minYear": 2020, "minRating": 4, "sort": "rating_desc"}) == [1]
    assert ids({"genre": "Fiction", "tag": "advanced"}) == []
    for sort, expected in {"rating_desc": [2, 1, 3], "year_desc": [2, 1, 3], "year_asc": [3, 1, 2], "title_asc": [1, 2, 3], "availability_desc": [1, 3, 2]}.items():
        assert ids({"sort": sort}) == expected


def test_admin_catalog_can_include_retired_copies(client_db):
    client, db, user = client_db
    book_id = client.post("/admin/books", json=BOOK).json()["id"]
    copy_id = client.post(f"/admin/books/{book_id}/copies").json()["bookCopyId"]
    assert client.delete(f"/admin/book-copies/{copy_id}").status_code == 200
    default = client.get("/admin/books").json()[0]
    assert default["copies"] == [] and default["totalCopies"] == 0
    included = client.get("/admin/books", params={"includeRetired": "true"}).json()[0]
    assert included["copies"] == [{"bookCopyId": copy_id, "status": "retired"}]
    assert included["totalCopies"] == 0
    app.dependency_overrides[get_current_user] = lambda: user
    assert client.get("/admin/books", params={"includeRetired": "true"}).status_code == 403


def test_multiple_tag_modes_preserve_default_and_combine_filters(client_db):
    client, db, _ = client_db
    for title, tags in [("Both", ["python", "beginner"]), ("One", ["python"]), ("Other", ["beginner"])]:
        response = client.post("/admin/books", json={**BOOK, "title": title, "tags": tags})
        assert response.status_code == 201
        if title != "Other":
            assert client.post(f"/admin/books/{response.json()['id']}/copies").status_code == 201
    def titles(params):
        response = client.get("/books", params=params)
        assert response.status_code == 200
        return {item["title"] for item in response.json()}
    tags = [("tag", "python"), ("tag", "beginner")]
    assert titles(tags) == titles(tags + [("tagMode", "all")]) == {"Both"}
    assert titles(tags + [("tagMode", "any")]) == {"Both", "One", "Other"}
    assert titles(tags + [("tagMode", "any"), ("genre", "Computing"), ("available", "true")]) == {"Both", "One"}
    assert client.get("/books", params={"tagMode": "invalid"}).status_code == 400
    assert [item["title"] for item in client.get("/books", params={"sort": "title_desc"}).json()] == ["Other", "One", "Both"]



def test_reservation_creation_time_in_user_and_admin_responses(client_db):
    client, db, _ = client_db
    book_id = client.post("/admin/books", json=BOOK).json()["id"]
    db.add(Reservation(user_id=1, book_id=book_id, status="waiting"))
    db.commit()
    user_row = client.get("/me/reservations").json()[0]
    admin_row = client.get("/admin/reservations").json()[0]
    assert user_row["createdAt"] is not None
    assert user_row["createdAt"] == admin_row["createdAt"]


def test_delete_unused_book_and_safe_copies(client_db):
    client, db, _ = client_db
    book_id = client.post('/admin/books', json=BOOK).json()['id']
    first = client.post(f'/admin/books/{book_id}/copies').json()['bookCopyId']
    second = client.post(f'/admin/books/{book_id}/copies').json()['bookCopyId']
    assert client.delete(f'/admin/book-copies/{second}').status_code == 200
    assert client.delete(f'/admin/books/{book_id}').status_code == 200
    assert db.get(Book, book_id) is None
    assert db.get(BookCopy, first) is None and db.get(BookCopy, second) is None
    assert client.delete(f'/admin/books/{book_id}').status_code == 404


@pytest.mark.parametrize('status', ['rented', 'reserved'])
def test_delete_book_rejects_unavailable_copy(client_db, status):
    client, db, _ = client_db
    book_id = client.post('/admin/books', json=BOOK).json()['id']
    db.add(BookCopy(id='protected-copy', book_id=book_id, status=status)); db.commit()
    assert client.delete(f'/admin/books/{book_id}').status_code == 409
    assert db.get(BookCopy, 'protected-copy') is not None


@pytest.mark.parametrize('kind,status', [('rental','active'), ('rental','returned'), ('reservation','waiting'), ('reservation','ready'), ('reservation','cancelled'), ('review','')])
def test_delete_book_rejects_history(client_db, kind, status):
    from app.models.review import Review
    client, db, _ = client_db
    book_id = client.post('/admin/books', json=BOOK).json()['id']
    db.add(BookCopy(id='copy-history', book_id=book_id, status='retired')); db.flush()
    if kind == 'rental':
        row = Rental(user_id=2, book_id=book_id, book_copy_id='copy-history', start_date=date.today(), due_date=date.today(), status=status)
    elif kind == 'reservation':
        row = Reservation(user_id=2, book_id=book_id, book_copy_id='copy-history' if status == 'ready' else None, status=status)
    else:
        row = Review(user_id=2, book_id=book_id, rating=5)
    db.add(row); db.commit()
    response = client.delete(f'/admin/books/{book_id}')
    assert response.status_code == 409 and 'historical' in response.json()['detail']
    assert db.get(Book, book_id) is not None and db.get(BookCopy, 'copy-history') is not None


def test_delete_tag_detaches_books_and_requires_admin(client_db):
    client, db, user = client_db
    book_id = client.post('/admin/books', json=BOOK).json()['id']
    unused = Tag(name='unused'); db.add(unused); db.commit(); unused_id = unused.id
    details = client.get('/admin/tag-details').json()
    used = next(tag for tag in details if tag['name'] == 'systems')
    assert used['bookCount'] == 1
    assert client.delete(f'/admin/tags/{unused_id}').status_code == 200
    assert client.delete(f"/admin/tags/{used['id']}").status_code == 200
    db.expire_all()
    assert db.get(Book, book_id) is not None and db.get(Book, book_id).tags == []
    assert client.delete('/admin/tags/999999').status_code == 404
    app.dependency_overrides[get_current_user] = lambda: user
    assert client.delete(f'/admin/books/{book_id}').status_code == 403
    assert client.get('/admin/tag-details').status_code == 403
    assert client.delete('/admin/tags/999999').status_code == 403
