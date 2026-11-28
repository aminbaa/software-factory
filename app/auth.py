import sqlite3

from fastapi import Depends, HTTPException, Request

from app.db import get_db

_CHALLENGE = {"WWW-Authenticate": "Bearer"}


def current_user(request: Request, db: sqlite3.Connection = Depends(get_db)) -> dict:
    header = request.headers.get("Authorization")
    if header is None:
        raise HTTPException(401, "Missing bearer token", headers=_CHALLENGE)
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            401, "Authorization header must be 'Bearer <token>'", headers=_CHALLENGE
        )
    row = db.execute("SELECT * FROM users WHERE token = ?", (token,)).fetchone()
    if row is None:
        raise HTTPException(401, "Unknown token", headers=_CHALLENGE)
    return dict(row)


def require_role(*roles: str):
    def check(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, "Not allowed for your role")
        return user

    return check
