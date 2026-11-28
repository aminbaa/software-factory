import pytest

from tests.conftest import NEW_EXPENSE, as_user


def test_create_makes_draft_owned_by_caller(client):
    r = client.post("/expenses", json=NEW_EXPENSE, headers=as_user("sam"))
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "draft"
    assert body["owner_id"] == 4
    assert body["currency"] == "USD"


@pytest.mark.parametrize("patch", [{"amount_cents": 0}, {"currency": "usd"}, {"merchant": ""}])
def test_create_validates_input(client, patch):
    r = client.post("/expenses", json={**NEW_EXPENSE, **patch}, headers=as_user("sam"))
    assert r.status_code == 422


def test_owner_can_get_expense(client, draft_id):
    assert client.get(f"/expenses/{draft_id}", headers=as_user("sam")).status_code == 200


def test_unrelated_user_cannot_get_expense(client, draft_id):
    assert client.get(f"/expenses/{draft_id}", headers=as_user("dana")).status_code == 403


def test_missing_expense_is_404(client):
    assert client.get("/expenses/999", headers=as_user("priya")).status_code == 404


def test_employee_lists_only_own(client):
    r = client.get("/expenses", headers=as_user("sam"))
    assert r.status_code == 200
    assert {e["owner_id"] for e in r.json()} == {4}


def test_manager_lists_own_and_reports(client):
    r = client.get("/expenses", headers=as_user("marcus"))
    assert {e["owner_id"] for e in r.json()} == {2, 4, 5}


def test_finance_lists_all(client):
    assert len(client.get("/expenses", headers=as_user("priya")).json()) == 15


def test_owner_submits_draft(client, draft_id):
    r = client.post(f"/expenses/{draft_id}/submit", headers=as_user("sam"))
    assert r.json()["status"] == "submitted"


def test_only_owner_can_submit(client, draft_id):
    assert client.post(f"/expenses/{draft_id}/submit", headers=as_user("marcus")).status_code == 403


def test_submit_non_draft_is_409(client, submitted_id):
    assert (
        client.post(f"/expenses/{submitted_id}/submit", headers=as_user("sam")).status_code == 409
    )


def test_manager_approves(client, submitted_id):
    r = client.post(f"/expenses/{submitted_id}/approve", headers=as_user("marcus"))
    body = r.json()
    assert body["status"] == "approved"
    assert body["decided_by"] == 2
    assert body["decided_at"]


def test_finance_rejects(client, submitted_id):
    r = client.post(f"/expenses/{submitted_id}/reject", headers=as_user("priya"))
    assert r.json()["status"] == "rejected"


def test_other_managers_cannot_decide(client, submitted_id):
    assert (
        client.post(f"/expenses/{submitted_id}/approve", headers=as_user("elena")).status_code
        == 403
    )


def test_employee_cannot_decide(client, submitted_id):
    assert (
        client.post(f"/expenses/{submitted_id}/approve", headers=as_user("jo")).status_code == 403
    )


def test_nobody_decides_own_expense(client):
    created = client.post("/expenses", json=NEW_EXPENSE, headers=as_user("marcus")).json()
    client.post(f"/expenses/{created['id']}/submit", headers=as_user("marcus"))
    r = client.post(f"/expenses/{created['id']}/approve", headers=as_user("marcus"))
    assert r.status_code == 403


@pytest.mark.parametrize(
    ("first", "second", "state"),
    [
        ("approve", "approve", "approved"),
        ("reject", "reject", "rejected"),
        ("reject", "approve", "rejected"),
        ("approve", "reject", "approved"),
    ],
)
def test_deciding_twice_is_409_and_unchanged(client, submitted_id, first, second, state):
    r1 = client.post(f"/expenses/{submitted_id}/{first}", headers=as_user("marcus"))
    assert r1.status_code == 200
    r2 = client.post(f"/expenses/{submitted_id}/{second}", headers=as_user("priya"))
    assert r2.status_code == 409
    assert r2.json()["detail"] == f"Expense already {state}"
    after = client.get(f"/expenses/{submitted_id}", headers=as_user("marcus")).json()
    assert after["status"] == state
    assert after["decided_by"] == r1.json()["decided_by"]
    assert after["decided_at"] == r1.json()["decided_at"]


def test_approving_a_draft_is_409(client, draft_id):
    assert (
        client.post(f"/expenses/{draft_id}/approve", headers=as_user("marcus")).status_code == 409
    )
