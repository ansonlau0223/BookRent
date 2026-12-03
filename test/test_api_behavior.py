from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_missing_auth_returns_401():
    response = client.get(
        "/auth/me"
    )

    assert response.status_code == 401


def test_invalid_registration_returns_400():
    response = client.post(
        "/auth/register",
        json={
            "email": "not-an-email",
            "password": "abc"
        }
    )

    assert response.status_code == 400


def test_liveness():
    response = client.get(
        "/health/live"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ok"