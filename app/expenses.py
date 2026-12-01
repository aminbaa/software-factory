import sqlite3
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app.auth import current_user, require_role
from app.db import get_db

router = APIRouter(prefix="/expenses", tags=["expenses"])

NEXT_STATUSES = {
    "draft": {"submitted"},
    "submitted": {"approved", "rejected"},
}


class ExpenseIn(BaseModel):
    merchant: str = Field(min_length=1)
    description: str = ""
    amount_cents: int = Field(gt=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    spent_on: date
    category: Literal["travel", "meals", "software", "office", "other"] = "other"


class RejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("reason must not be blank")
        return v


def load_expense(db: sqlite3.Connection, expense_id: int) -> dict:
    row = db.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Expense not found")
    return dict(row)


def manager_of(db: sqlite3.Connection, user_id: int) -> int | None:
    row = db.execute("SELECT manager_id FROM users WHERE id = ?", (user_id,)).fetchone()
    return row["manager_id"] if row else None


def can_view(db: sqlite3.Connection, user: dict, expense: dict) -> bool:
    return (
        user["role"] == "finance"
        or expense["owner_id"] == user["id"]
        or manager_of(db, expense["owner_id"]) == user["id"]
    )


def visible_expense(db: sqlite3.Connection, user: dict, expense_id: int) -> dict:
    expense = load_expense(db, expense_id)
    if not can_view(db, user, expense):
        raise HTTPException(403, "Not allowed to view this expense")
    return expense


@router.post("", status_code=201)
def create_expense(
    body: ExpenseIn, user: dict = Depends(current_user), db: sqlite3.Connection = Depends(get_db)
):
    cur = db.execute(
        "INSERT INTO expenses (owner_id, merchant, description, amount_cents, currency,"
        " spent_on, status, created_at, category)"
        " VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, ?)",
        (
            user["id"],
            body.merchant,
            body.description,
            body.amount_cents,
            body.currency,
            body.spent_on.isoformat(),
            datetime.now(UTC).isoformat(timespec="seconds"),
            body.category,
        ),
    )
    return load_expense(db, cur.lastrowid)


@router.get("")
def list_expenses(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: dict = Depends(current_user),
    db: sqlite3.Connection = Depends(get_db),
):
    """List expenses visible to the caller, newest first.

    **Visibility by role**
    - employee: own expenses only
    - manager: own expenses and those of direct reports
    - finance: all expenses

    **Paging**: `limit` (default 50, 1-200) and `offset` (default 0, >= 0).
    Out-of-range values get a 422. Page through by increasing `offset` by
    `limit` until fewer than `limit` rows come back.

    **Order**: `spent_on` descending, then `id` ascending (stable across pages).

    **Response**: a JSON array of expense objects. `amount_cents` is an integer
    number of minor units (cents) in the submitted `currency` (ISO 4217 code,
    e.g. `USD`); no currency conversion is applied.
    """
    if user["role"] == "finance":
        rows = db.execute(
            "SELECT * FROM expenses ORDER BY spent_on DESC, id LIMIT ? OFFSET ?",
            (limit, offset),
        )
    elif user["role"] == "manager":
        rows = db.execute(
            "SELECT e.* FROM expenses e JOIN users u ON u.id = e.owner_id"
            " WHERE e.owner_id = ? OR u.manager_id = ?"
            " ORDER BY e.spent_on DESC, e.id LIMIT ? OFFSET ?",
            (user["id"], user["id"], limit, offset),
        )
    else:
        rows = db.execute(
            "SELECT * FROM expenses WHERE owner_id = ? ORDER BY spent_on DESC, id LIMIT ? OFFSET ?",
            (user["id"], limit, offset),
        )
    return [dict(r) for r in rows]


@router.get("/{expense_id}")
def get_expense(
    expense_id: int, user: dict = Depends(current_user), db: sqlite3.Connection = Depends(get_db)
):
    return visible_expense(db, user, expense_id)


@router.post("/{expense_id}/submit")
def submit_expense(
    expense_id: int, user: dict = Depends(current_user), db: sqlite3.Connection = Depends(get_db)
):
    expense = load_expense(db, expense_id)
    if expense["owner_id"] != user["id"]:
        raise HTTPException(403, "Only the owner can submit an expense")
    if expense["status"] != "draft":
        raise HTTPException(409, f"Cannot submit an expense that is {expense['status']}")
    db.execute("UPDATE expenses SET status = 'submitted' WHERE id = ?", (expense_id,))
    return load_expense(db, expense_id)


def decide(
    db: sqlite3.Connection, user: dict, expense_id: int, new_status: str, reason: str | None = None
) -> dict:
    expense = load_expense(db, expense_id)
    if expense["owner_id"] == user["id"]:
        raise HTTPException(403, "You cannot decide your own expense")
    if user["role"] != "finance" and manager_of(db, expense["owner_id"]) != user["id"]:
        raise HTTPException(403, "Only the owner's manager or finance can decide")
    status = expense["status"]
    if status in ("approved", "rejected"):
        raise HTTPException(409, f"Expense already {status}")
    if new_status not in NEXT_STATUSES.get(status, set()):
        raise HTTPException(409, f"Cannot move an expense from {status} to {new_status}")
    db.execute(
        "UPDATE expenses SET status = ?, decided_by = ?, decided_at = ?, reject_reason = ?"
        " WHERE id = ?",
        (
            new_status,
            user["id"],
            datetime.now(UTC).isoformat(timespec="seconds"),
            reason,
            expense_id,
        ),
    )
    return load_expense(db, expense_id)


@router.post("/{expense_id}/approve")
def approve_expense(
    expense_id: int,
    user: dict = Depends(require_role("manager", "finance")),
    db: sqlite3.Connection = Depends(get_db),
):
    return decide(db, user, expense_id, "approved")


@router.post("/{expense_id}/reject")
def reject_expense(
    expense_id: int,
    body: RejectIn,
    user: dict = Depends(require_role("manager", "finance")),
    db: sqlite3.Connection = Depends(get_db),
):
    return decide(db, user, expense_id, "rejected", body.reason)
