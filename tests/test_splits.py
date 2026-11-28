from tests.conftest import NEW_EXPENSE, as_user


def test_even_split(client, draft_id):
    r = client.post(
        f"/expenses/{draft_id}/split", json={"user_ids": [4, 5, 6]}, headers=as_user("sam")
    )
    assert r.status_code == 200
    assert r.json() == [
        {"user_id": 4, "share_cents": 400},
        {"user_id": 5, "share_cents": 400},
        {"user_id": 6, "share_cents": 400},
    ]


def test_get_splits_returns_stored_shares(client, draft_id):
    client.post(f"/expenses/{draft_id}/split", json={"user_ids": [4, 5]}, headers=as_user("sam"))
    r = client.get(f"/expenses/{draft_id}/splits", headers=as_user("marcus"))
    assert [s["share_cents"] for s in r.json()] == [600, 600]


def test_resplit_replaces_previous_shares(client, draft_id):
    client.post(f"/expenses/{draft_id}/split", json={"user_ids": [4, 5, 6]}, headers=as_user("sam"))
    client.post(f"/expenses/{draft_id}/split", json={"user_ids": [4, 5]}, headers=as_user("sam"))
    assert len(client.get(f"/expenses/{draft_id}/splits", headers=as_user("sam")).json()) == 2


def test_only_owner_can_split(client, draft_id):
    r = client.post(
        f"/expenses/{draft_id}/split", json={"user_ids": [4, 5]}, headers=as_user("marcus")
    )
    assert r.status_code == 403


def test_unknown_user_is_422(client, draft_id):
    r = client.post(
        f"/expenses/{draft_id}/split", json={"user_ids": [4, 999]}, headers=as_user("sam")
    )
    assert r.status_code == 422


def test_duplicate_users_are_422(client, draft_id):
    r = client.post(
        f"/expenses/{draft_id}/split", json={"user_ids": [4, 4]}, headers=as_user("sam")
    )
    assert r.status_code == 422


def test_empty_user_list_is_422(client, draft_id):
    r = client.post(f"/expenses/{draft_id}/split", json={"user_ids": []}, headers=as_user("sam"))
    assert r.status_code == 422


def _split_amount(client, amount_cents, user_ids):
    body = dict(NEW_EXPENSE, amount_cents=amount_cents)
    expense = client.post("/expenses", json=body, headers=as_user("sam")).json()
    r = client.post(
        f"/expenses/{expense['id']}/split", json={"user_ids": user_ids}, headers=as_user("sam")
    )
    assert r.status_code == 200
    return {s["user_id"]: s["share_cents"] for s in r.json()}


def test_three_way_split_gives_leftover_cent_to_first_user(client):
    shares = _split_amount(client, 10000, [4, 5, 6])
    assert shares == {4: 3334, 5: 3333, 6: 3333}
    assert sum(shares.values()) == 10000


def test_split_with_remainder_two(client):
    shares = _split_amount(client, 1002, [6, 4, 5, 2])
    assert shares == {6: 251, 4: 251, 5: 250, 2: 250}
    assert sum(shares.values()) == 1002
