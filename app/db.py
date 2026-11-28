import sqlite3
from collections.abc import Iterator

from fastapi import Request

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK (role IN ('employee', 'manager', 'finance')),
    manager_id INTEGER REFERENCES users(id),
    work_phone TEXT,
    personal_phone TEXT,
    token TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    merchant TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    amount_cents INTEGER NOT NULL,
    currency TEXT NOT NULL,
    spent_on TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('draft', 'submitted', 'approved', 'rejected')),
    created_at TEXT NOT NULL,
    decided_by INTEGER REFERENCES users(id),
    decided_at TEXT,
    category TEXT NOT NULL DEFAULT 'other'
        CHECK (category IN ('travel', 'meals', 'software', 'office', 'other')),
    reject_reason TEXT
);
CREATE TABLE IF NOT EXISTS splits (
    expense_id INTEGER NOT NULL REFERENCES expenses(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    share_cents INTEGER NOT NULL,
    PRIMARY KEY (expense_id, user_id)
);
"""

USERS = [
    (
        1,
        "Priya Nair",
        "priya.nair@example.com",
        "finance",
        None,
        "+1-555-0101",
        "+1-555-0201",
        "token-priya",
    ),
    (
        2,
        "Marcus Webb",
        "marcus.webb@example.com",
        "manager",
        None,
        "+1-555-0102",
        "+1-555-0202",
        "token-marcus",
    ),
    (
        3,
        "Elena Rossi",
        "elena.rossi@example.com",
        "manager",
        None,
        "+1-555-0103",
        "+1-555-0203",
        "token-elena",
    ),
    (
        4,
        "Sam Okafor",
        "sam.okafor@example.com",
        "employee",
        2,
        "+1-555-0104",
        "+1-555-0204",
        "token-sam",
    ),
    (
        5,
        "Jo Tremblay",
        "jo.tremblay@example.com",
        "employee",
        2,
        "+1-555-0105",
        "+1-555-0205",
        "token-jo",
    ),
    (
        6,
        "Dana Lindqvist",
        "dana.lindqvist@example.com",
        "employee",
        3,
        "+1-555-0106",
        "+1-555-0206",
        "token-dana",
    ),
]

# owner, merchant, description, amount_cents, currency, spent_on, status, decided_by
EXPENSES = [
    (4, "Northwind Air", "Flight to Toronto", 48250, "CAD", "2026-09-02", "approved", 2),
    (4, "Cafe Lumen", "Client lunch", 6420, "USD", "2026-09-10", "approved", 2),
    (4, "Parkside Hotel", "Two nights, conference", 31800, "USD", "2026-09-18", "submitted", None),
    (4, "Office Mart", "Notebooks and pens", 2315, "USD", "2026-10-01", "draft", None),
    (5, "Rail Europe", "Train to Berlin", 12900, "EUR", "2026-09-05", "approved", 1),
    (5, "Bistro Marais", "Team dinner", 21075, "EUR", "2026-09-06", "rejected", 2),
    (5, "CloudDesk", "Monthly SaaS seat", 1900, "USD", "2026-10-03", "submitted", None),
    (5, "Taxi Co", "Airport ride", 4550, "CAD", "2026-10-12", "draft", None),
    (6, "Harbor Print", "Poster printing", 9999, "USD", "2026-09-22", "approved", 3),
    (6, "Metro Transit", "Monthly pass", 15600, "CAD", "2026-10-01", "submitted", None),
    (6, "Alpine Lodge", "Offsite accommodation", 87000, "EUR", "2026-10-08", "submitted", None),
    (6, "Bean Counter", "Coffee for workshop", 3380, "USD", "2026-10-15", "draft", None),
    (2, "Summit Events", "Industry conference pass", 129900, "USD", "2026-09-14", "approved", 1),
    (3, "Lakeview Bistro", "Planning dinner", 18840, "CAD", "2026-10-09", "submitted", None),
    (1, "Ledger Tools", "Annual licence", 54000, "USD", "2026-09-30", "draft", None),
]


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: str) -> None:
    conn = connect(path)
    with conn:
        conn.executescript(SCHEMA)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(expenses)")}
        if "category" not in columns:
            conn.execute(
                "ALTER TABLE expenses ADD COLUMN category TEXT NOT NULL DEFAULT 'other'"
                " CHECK (category IN ('travel', 'meals', 'software', 'office', 'other'))"
            )
        if "reject_reason" not in columns:
            conn.execute("ALTER TABLE expenses ADD COLUMN reject_reason TEXT")
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            seed(conn)
    conn.close()


def seed(conn: sqlite3.Connection) -> None:
    conn.executemany("INSERT INTO users VALUES (?, ?, ?, ?, ?, ?, ?, ?)", USERS)
    for owner, merchant, desc, cents, currency, spent_on, status, decider in EXPENSES:
        decided_at = f"{spent_on}T17:00:00+00:00" if decider else None
        conn.execute(
            "INSERT INTO expenses (owner_id, merchant, description, amount_cents, currency,"
            " spent_on, status, created_at, decided_by, decided_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                owner,
                merchant,
                desc,
                cents,
                currency,
                spent_on,
                status,
                f"{spent_on}T09:00:00+00:00",
                decider,
                decided_at,
            ),
        )


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    conn = connect(request.app.state.db_path)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
