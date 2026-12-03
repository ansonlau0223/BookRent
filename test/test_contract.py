import json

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