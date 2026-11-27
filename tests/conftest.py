import pytest
from fastapi.testclient import TestClient

from app.main import create_app

TOKENS = {
    "priya": "token-priya",  # finance
    "marcus": "token-marcus",  # manager of sam and jo
    "elena": "token-elena",  # manager of dana
    "sam": "token-sam",
    "jo": "token-jo",
    "dana": "token-dana",
}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(str(tmp_path / "test.db"))) as c:
        yield c


def as_user(name: str) -> dict:
    return {"Authorization": f"Bearer {TOKENS[name]}"}


NEW_EXPENSE = {
    "merchant": "Test Cafe",
    "description": "Coffee",
    "amount_cents": 1200,
    "currency": "USD",
    "spent_on": "2026-11-01",
}


@pytest.fixture
def draft_id(client):
    """A draft expense owned by Sam."""
    r = client.post("/expenses", json=NEW_EXPENSE, headers=as_user("sam"))
    return r.json()["id"]


@pytest.fixture
def submitted_id(client, draft_id):
    client.post(f"/expenses/{draft_id}/submit", headers=as_user("sam"))
    return draft_id
