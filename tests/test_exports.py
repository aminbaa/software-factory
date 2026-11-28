import csv
import io

from app.exports import HEADER
from tests.conftest import NEW_EXPENSE, as_user

URL = "/exports/expenses.csv"


def rows(r):
    return list(csv.reader(io.StringIO(r.text)))


def make_approved(client, **patch):
    r = client.post("/expenses", json={**NEW_EXPENSE, **patch}, headers=as_user("sam"))
    eid = r.json()["id"]
    client.post(f"/expenses/{eid}/submit", headers=as_user("sam"))
    client.post(f"/expenses/{eid}/approve", headers=as_user("marcus"))
    return eid


def test_non_finance_forbidden(client):
    assert (
        client.get(URL, params={"month": "2026-11"}, headers=as_user("marcus")).status_code == 403
    )


def test_unauthenticated(client):
    assert client.get(URL, params={"month": "2026-11"}).status_code == 401


def test_bad_month(client):
    for m in ["2026-13", "2026-1", "nope", "2026-11-01"]:
        r = client.get(URL, params={"month": m}, headers=as_user("priya"))
        assert r.status_code == 422


def test_missing_month(client):
    assert client.get(URL, headers=as_user("priya")).status_code == 422


def test_empty_month_has_only_header(client):
    r = client.get(URL, params={"month": "1999-01"}, headers=as_user("priya"))
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert rows(r) == [HEADER]
    assert HEADER == [
        "id",
        "owner email",
        "merchant",
        "description",
        "amount",
        "currency",
        "spent_on",
        "approved by",
        "approved at",
    ]


def test_filters_and_formats(client):
    eid = make_approved(client, amount_cents=1250, spent_on="2031-03-31")
    make_approved(client, spent_on="2031-04-01")
    make_approved(client, spent_on="2031-02-28")
    draft = {**NEW_EXPENSE, "spent_on": "2031-03-10"}
    assert client.post("/expenses", json=draft, headers=as_user("sam")).status_code == 201
    r = client.get(URL, params={"month": "2031-03"}, headers=as_user("priya"))
    data = rows(r)
    assert len(data) == 2
    row = dict(zip(data[0], data[1], strict=True))
    assert row["id"] == str(eid)
    assert row["amount"] == "12.50"
    assert row["currency"] == "USD"
    assert row["spent_on"] == "2031-03-31"
    assert row["owner email"].endswith("@example.com")
    assert row["approved by"].endswith("@example.com")
    assert row["approved at"]


def test_december_month(client):
    make_approved(client, spent_on="2031-12-31")
    r = client.get(URL, params={"month": "2031-12"}, headers=as_user("priya"))
    assert len(rows(r)) == 2


def test_formula_cells_escaped(client):
    make_approved(client, merchant="=HYPERLINK(1)", description="@x", spent_on="2031-05-05")
    r = client.get(URL, params={"month": "2031-05"}, headers=as_user("priya"))
    row = rows(r)[1]
    assert row[2] == "'=HYPERLINK(1)"
    assert row[3] == "'@x"
