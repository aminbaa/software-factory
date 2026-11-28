import csv
import io
import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.auth import require_role
from app.db import get_db

router = APIRouter(prefix="/exports", tags=["exports"])

HEADER = [
    "id",
    "owner email",
    "merchant",
    "description",
    "amount",
    "currency",
    "spent_on",
    "approved by",
    "approved at",
]
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: str | None) -> str:
    """Neutralise spreadsheet formulas in user-supplied text."""
    value = value or ""
    return "'" + value if value.startswith(FORMULA_PREFIXES) else value


def format_amount(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def month_bounds(month: str) -> tuple[str, str]:
    year, mon = int(month[:4]), int(month[5:])
    start = date(year, mon, 1)
    end = date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)
    return start.isoformat(), end.isoformat()


@router.get("/expenses.csv")
def export_expenses(
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    _: dict = Depends(require_role("finance")),
    db: sqlite3.Connection = Depends(get_db),
):
    start, end = month_bounds(month)
    rows = db.execute(
        "SELECT e.id, o.email AS owner_email, e.merchant, e.description, e.amount_cents,"
        " e.currency, e.spent_on, a.email AS approver_email, e.decided_at"
        " FROM expenses e"
        " JOIN users o ON o.id = e.owner_id"
        " LEFT JOIN users a ON a.id = e.decided_by"
        " WHERE e.status = 'approved' AND e.spent_on >= ? AND e.spent_on < ?"
        " ORDER BY e.id",
        (start, end),
    ).fetchall()
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(HEADER)
    for r in rows:
        writer.writerow(
            [
                r["id"],
                safe_cell(r["owner_email"]),
                safe_cell(r["merchant"]),
                safe_cell(r["description"]),
                format_amount(r["amount_cents"]),
                r["currency"],
                r["spent_on"],
                safe_cell(r["approver_email"]),
                r["decided_at"] or "",
            ]
        )
    return Response(
        out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="expenses-{month}.csv"'},
    )
