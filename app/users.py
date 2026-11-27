import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.auth import current_user
from app.db import get_db

router = APIRouter(prefix="/users", tags=["users"])


def public(user: dict) -> dict:
    return {k: user[k] for k in ("id", "name", "email", "role", "work_phone")}


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return public(user)


@router.get("/{user_id}")
def get_user(
    user_id: int, user: dict = Depends(current_user), db: sqlite3.Connection = Depends(get_db)
):
    row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "User not found")
    target = dict(row)
    allowed = (
        user["id"] == target["id"]
        or user["id"] == target["manager_id"]
        or user["role"] == "finance"
    )
    if not allowed:
        raise HTTPException(403, "Not allowed to view this user")
    return public(target)
