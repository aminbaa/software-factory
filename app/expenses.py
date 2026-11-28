import sqlite3
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException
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
        " spent_on, status, created_at) VALUES (?, ?, ?, ?, ?, ?, 'draft', ?)",
        (
            user["id"],
            body.merchant,
            body.description,
            body.amount_cents,
            body.currency,
            body.spent_on.isoformat(),
            datetime.now(UTC).isoformat(timespec="seconds"),
        ),
    )
    return load_expense(db, cur.lastrowid)


@router.get("")
def list_expenses(user: dict = Depends(current_user), db: sqlite3.Connection = Depends(get_db)):
    if user["role"] == "finance":
        rows = db.execute("SELECT * FROM expenses ORDER BY id")
    elif user["role"] == "manager":
        rows = db.execute(
            "SELECT e.* FROM expenses e JOIN users u ON u.id = e.owner_id"
            " WHERE e.owner_id = ? OR u.manager_id = ? ORDER BY e.id",
            (user["id"], user["id"]),
        )
    else:
        rows = db.execute("SELECT * FROM expenses WHERE owner_id = ? ORDER BY id", (user["id"],))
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
    if new_status not in NEXT_STATUSES[expense["status"]]:
        raise HTTPException(409, f"Cannot move an expense from {expense['status']} to {new_status}")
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
