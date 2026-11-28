from tests.conftest import NEW_EXPENSE, as_user

URL = "/reimbursements"


def make(client, approve=True, **patch):
    body = dict(NEW_EXPENSE, **patch)
    eid = client.post("/expenses", json=body, headers=as_user("sam")).json()["id"]
    client.post(f"/expenses/{eid}/submit", headers=as_user("sam"))
    if approve:
        client.post(f"/expenses/{eid}/approve", headers=as_user("marcus"))
    return eid


def get(client, month="2026-11"):
    return client.get(URL, params={"month": month}, headers=as_user("priya"))


def test_forbidden_and_unauthenticated(client):
    r = client.get(URL, params={"month": "2026-11"}, headers=as_user("marcus"))
    assert r.status_code == 403
    assert client.get(URL, params={"month": "2026-11"}).status_code == 401


def test_bad_month(client):
    for m in ["2026-13", "2026-1", "nope"]:
        assert get(client, m).status_code == 422
    assert client.get(URL, headers=as_user("priya")).status_code == 422


def test_totals_per_currency_exact(client):
    make(client, amount_cents=10001, currency="CAD")
    make(client, amount_cents=13999, currency="CAD")
    make(client, amount_cents=8510, currency="EUR")
    lines = get(client).json()
    assert [(r["currency"], r["total_cents"]) for r in lines] == [
        ("CAD", 24000),
        ("EUR", 8510),
    ]
    assert len({r["employee_id"] for r in lines}) == 1
    assert all("personal_phone" not in r for r in lines)


def test_month_uses_spent_on(client):
    make(client, amount_cents=500, spent_on="2030-09-30")
    assert [r["total_cents"] for r in get(client, "2030-09").json()] == [500]
    assert get(client, "2030-10").json() == []


def test_excludes_non_approved(client):
    make(client, approve=False, amount_cents=700)
    assert get(client).json() == []
