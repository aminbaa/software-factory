import sqlite3

from fastapi import APIRouter, Depends, Query

from app.auth import require_role
from app.db import get_db
from app.exports import month_bounds

router = APIRouter(prefix="/reimbursements", tags=["reimbursements"])


@router.get("")
def reimbursement_summary(
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    _: dict = Depends(require_role("finance")),
    db: sqlite3.Connection = Depends(get_db),
):
    """Approved totals per employee and currency, by spent_on month. Never converted."""
    start, end = month_bounds(month)
    rows = db.execute(
        "SELECT o.id AS employee_id, o.name AS employee_name, o.email AS employee_email,"
        " e.currency, SUM(e.amount_cents) AS total_cents"
        " FROM expenses e JOIN users o ON o.id = e.owner_id"
        " WHERE e.status = 'approved' AND e.spent_on >= ? AND e.spent_on < ?"
        " GROUP BY o.id, e.currency ORDER BY o.id, e.currency",
        (start, end),
    ).fetchall()
    return [dict(r) for r in rows]
