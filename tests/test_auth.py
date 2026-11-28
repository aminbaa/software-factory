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


def test_missing_header_keeps_message(client):
    r = client.get("/users/me")
    assert r.status_code == 401
    assert r.json()["detail"] == "Missing bearer token"
    assert r.headers["WWW-Authenticate"] == "Bearer"


def test_malformed_header_says_bearer_format(client):
    for value in ("token-abc", "Bearer", "Basic token-sam"):
        r = client.get("/users/me", headers={"Authorization": value})
        assert r.status_code == 401
        assert "Bearer <token>" in r.json()["detail"]
        assert "token-abc" not in r.json()["detail"]
        assert "token-sam" not in r.json()["detail"]
        assert r.headers["WWW-Authenticate"] == "Bearer"


def test_unknown_token_has_challenge_header(client):
    r = client.get("/users/me", headers={"Authorization": "Bearer nope"})
    assert r.headers["WWW-Authenticate"] == "Bearer"


def test_valid_token_resolves_user(client):
    assert client.get("/users/me", headers=as_user("sam")).json()["name"] == "Sam Okafor"
