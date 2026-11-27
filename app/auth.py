import sqlite3

from fastapi import Depends, HTTPException, Request

from app.db import get_db


def current_user(request: Request, db: sqlite3.Connection = Depends(get_db)) -> dict:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Missing bearer token")
    row = db.execute("SELECT * FROM users WHERE token = ?", (token,)).fetchone()
    if row is None:
        raise HTTPException(401, "Unknown token")
    return dict(row)


def require_role(*roles: str):
    def check(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, "Not allowed for your role")
        return user

    return check
