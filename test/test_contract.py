import json
from fastapi.testclient import TestClient

from app.main import app


def test_openapi_contract_matches_app():
    with open(
        "contract/openapi.json",
        "r",
        encoding="utf-8"
    ) as file:
        committed_contract = json.load(file)

    generated_contract = app.openapi()

    assert (
        committed_contract
        == generated_contract
    )
    response = TestClient(app).get("/openapi.json")
    assert response.status_code == 200
    assert response.json() == committed_contract
