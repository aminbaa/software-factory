from tests.conftest import as_user

SAM = 4


def test_me_has_no_personal_phone(client):
    body = client.get("/users/me", headers=as_user("sam")).json()
    assert body["role"] == "employee"
    assert "personal_phone" not in body


def test_self_can_view(client):
    assert client.get(f"/users/{SAM}", headers=as_user("sam")).status_code == 200


def test_manager_can_view_report(client):
    assert client.get(f"/users/{SAM}", headers=as_user("marcus")).status_code == 200


def test_finance_can_view_anyone(client):
    r = client.get(f"/users/{SAM}", headers=as_user("priya"))
    assert r.status_code == 200
    assert set(r.json()) == {"id", "name", "email", "role", "work_phone"}


def test_peer_cannot_view(client):
    assert client.get(f"/users/{SAM}", headers=as_user("jo")).status_code == 403


def test_other_team_manager_cannot_view(client):
    assert client.get(f"/users/{SAM}", headers=as_user("elena")).status_code == 403


def test_unknown_user_is_404(client):
    assert client.get("/users/999", headers=as_user("priya")).status_code == 404
