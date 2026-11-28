import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth import current_user
from app.db import get_db
from app.expenses import load_expense, visible_expense

router = APIRouter(prefix="/expenses", tags=["splits"])


class SplitIn(BaseModel):
    user_ids: list[int] = Field(min_length=1)


def list_splits(db: sqlite3.Connection, expense_id: int) -> list[dict]:
    rows = db.execute(
        "SELECT user_id, share_cents FROM splits WHERE expense_id = ? ORDER BY user_id",
        (expense_id,),
    )
    return [dict(r) for r in rows]


@router.post("/{expense_id}/split")
def split_expense(
    expense_id: int,
    body: SplitIn,
    user: dict = Depends(current_user),
    db: sqlite3.Connection = Depends(get_db),
):
    expense = load_expense(db, expense_id)
    if expense["owner_id"] != user["id"]:
        raise HTTPException(403, "Only the owner can split an expense")
    if len(set(body.user_ids)) != len(body.user_ids):
        raise HTTPException(422, "user_ids must be unique")
    marks = ",".join("?" * len(body.user_ids))
    found = db.execute(
        f"SELECT COUNT(*) FROM users WHERE id IN ({marks})", body.user_ids
    ).fetchone()[0]
    if found != len(body.user_ids):
        raise HTTPException(422, "Unknown user in user_ids")
    base, remainder = divmod(expense["amount_cents"], len(body.user_ids))
    shares = [base + 1 if i < remainder else base for i in range(len(body.user_ids))]
    db.execute("DELETE FROM splits WHERE expense_id = ?", (expense_id,))
    db.executemany(
        "INSERT INTO splits (expense_id, user_id, share_cents) VALUES (?, ?, ?)",
        [(expense_id, uid, share) for uid, share in zip(body.user_ids, shares, strict=True)],
    )
    return list_splits(db, expense_id)


@router.get("/{expense_id}/splits")
def get_splits(
    expense_id: int, user: dict = Depends(current_user), db: sqlite3.Connection = Depends(get_db)
):
    visible_expense(db, user, expense_id)
    return list_splits(db, expense_id)
