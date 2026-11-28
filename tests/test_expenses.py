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


def test_list_ordered_by_spent_on_desc_then_id(client):
    rows = client.get("/expenses", headers=as_user("priya")).json()
    keys = [(r["spent_on"], -r["id"]) for r in rows]
    assert keys == sorted(keys, reverse=True)


def test_list_limit_and_offset_page_through_results(client):
    full = client.get("/expenses", headers=as_user("priya")).json()
    first = client.get("/expenses?limit=4", headers=as_user("priya")).json()
    second = client.get("/expenses?limit=4&offset=4", headers=as_user("priya")).json()
    assert first == full[:4]
    assert second == full[4:8]
    assert client.get("/expenses?offset=100", headers=as_user("priya")).json() == []


def test_list_paging_respects_visibility(client):
    r = client.get("/expenses?limit=200", headers=as_user("sam"))
    assert r.status_code == 200
    assert {e["owner_id"] for e in r.json()} == {4}


def test_list_default_limit_is_50_and_cap_is_200(client):
    for _ in range(60):
        client.post("/expenses", json=NEW_EXPENSE, headers=as_user("sam"))
    assert len(client.get("/expenses", headers=as_user("priya")).json()) == 50
    assert len(client.get("/expenses?limit=200", headers=as_user("priya")).json()) == 75


@pytest.mark.parametrize(
    "query", ["limit=0", "limit=201", "limit=-1", "limit=abc", "offset=-1", "offset=x"]
)
def test_list_invalid_paging_is_422(client, query):
    assert client.get(f"/expenses?{query}", headers=as_user("priya")).status_code == 422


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
    r = client.post(
        f"/expenses/{submitted_id}/reject", headers=as_user("priya"), json={"reason": "No receipt"}
    )
    assert r.json()["status"] == "rejected"
    assert r.json()["reject_reason"] == "No receipt"
    r = client.get(f"/expenses/{submitted_id}", headers=as_user("priya"))
    assert r.json()["reject_reason"] == "No receipt"


@pytest.mark.parametrize(
    "body", [None, {}, {"reason": ""}, {"reason": "  "}, {"reason": "x" * 501}]
)
def test_reject_requires_valid_reason(client, submitted_id, body):
    r = client.post(f"/expenses/{submitted_id}/reject", headers=as_user("priya"), json=body)
    assert r.status_code == 422


def test_reject_reason_max_length_ok(client, submitted_id):
    r = client.post(
        f"/expenses/{submitted_id}/reject", headers=as_user("priya"), json={"reason": "x" * 500}
    )
    assert r.status_code == 200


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
    body = {"reason": "no"} if first == "reject" else None
    r1 = client.post(f"/expenses/{submitted_id}/{first}", json=body, headers=as_user("marcus"))
    assert r1.status_code == 200
    body = {"reason": "no"} if second == "reject" else None
    r2 = client.post(f"/expenses/{submitted_id}/{second}", json=body, headers=as_user("priya"))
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


def test_category_defaults_to_other(client):
    r = client.post("/expenses", json=NEW_EXPENSE, headers=as_user("sam"))
    assert r.json()["category"] == "other"


def test_valid_category_is_accepted_and_returned(client):
    body = {**NEW_EXPENSE, "category": "travel"}
    r = client.post("/expenses", json=body, headers=as_user("sam"))
    assert r.status_code == 201
    assert r.json()["category"] == "travel"
    got = client.get(f"/expenses/{r.json()['id']}", headers=as_user("sam"))
    assert got.json()["category"] == "travel"
    listed = client.get("/expenses", headers=as_user("sam")).json()
    assert all("category" in e for e in listed)
    assert any(e["category"] == "travel" for e in listed)


def test_invalid_category_is_rejected(client):
    body = {**NEW_EXPENSE, "category": "snacks"}
    assert client.post("/expenses", json=body, headers=as_user("sam")).status_code == 422


def test_existing_database_is_migrated_with_other(tmp_path):
    import sqlite3

    from app.db import init_db

    path = str(tmp_path / "old.db")
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE expenses (id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL,"
        " merchant TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',"
        " amount_cents INTEGER NOT NULL, currency TEXT NOT NULL, spent_on TEXT NOT NULL,"
        " status TEXT NOT NULL, created_at TEXT NOT NULL, decided_by INTEGER, decided_at TEXT);"
        "INSERT INTO expenses (owner_id, merchant, amount_cents, currency, spent_on, status,"
        " created_at) VALUES (1, 'Old', 100, 'USD', '2026-01-01', 'draft', 'x');"
    )
    conn.commit()
    conn.close()
    init_db(path)
    init_db(path)
    conn = sqlite3.connect(path)
    rows = conn.execute("SELECT category FROM expenses WHERE merchant = 'Old'").fetchall()
    assert rows == [("other",)]
