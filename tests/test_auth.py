from tests.conftest import as_user


def test_health_needs_no_token(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_missing_token_is_401(client):
    assert client.get("/users/me").status_code == 401


def test_unknown_token_is_401(client):
    r = client.get("/users/me", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


def test_non_bearer_scheme_is_401(client):
    r = client.get("/users/me", headers={"Authorization": "Basic token-sam"})
    assert r.status_code == 401


def test_valid_token_resolves_user(client):
    assert client.get("/users/me", headers=as_user("sam")).json()["name"] == "Sam Okafor"
