"""SQLite persistence and reporting functions for Pennywise."""
from __future__ import annotations

import csv
import os
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any

DEFAULT_DB = Path.home() / ".pennywise" / "finance.db"


def database_path() -> Path:
    """Return the configured database path."""
    return Path(os.environ.get("PENNYWISE_DB", str(DEFAULT_DB))).expanduser()


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open a database connection and ensure the schema exists."""
    path = Path(db_path) if db_path else database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL CHECK (kind IN ('income', 'expense')),
            amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
            category TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            transaction_date TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    connection.commit()
    return connection


def to_cents(amount: float | str) -> int:
    """Convert a monetary amount to integer cents, avoiding float storage."""
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

    try:
        value = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError("Amount must be a valid number.") from exc
    if not value.is_finite() or value <= 0:
        raise ValueError("Amount must be greater than zero.")
    return int(value * 100)


def add_transaction(
    kind: str,
    amount: float | str,
    category: str,
    description: str = "",
    transaction_date: str | None = None,
    db_path: str | Path | None = None,
) -> int:
    """Insert a transaction and return its ID."""
    if kind not in {"income", "expense"}:
        raise ValueError("Type must be 'income' or 'expense'.")
    category = category.strip()
    if not category:
        raise ValueError("Category cannot be empty.")
    day = transaction_date or date.today().isoformat()
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("Date must use YYYY-MM-DD format.") from exc

    with connect(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO transactions
               (kind, amount_cents, category, description, transaction_date, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (kind, to_cents(amount), category, description.strip(), day,
             datetime.now().astimezone().isoformat(timespec="seconds")),
        )
        return int(cursor.lastrowid)


def list_transactions(
    month: str | None = None,
    kind: str | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return transactions newest first, optionally filtered by month and type."""
    if month:
        try:
            datetime.strptime(month, "%Y-%m")
        except ValueError as exc:
            raise ValueError("Month must use YYYY-MM format.") from exc
    if kind and kind not in {"income", "expense"}:
        raise ValueError("Type must be 'income' or 'expense'.")
    query = "SELECT * FROM transactions WHERE 1=1"
    params: list[Any] = []
    if month:
        query += " AND substr(transaction_date, 1, 7) = ?"
        params.append(month)
    if kind:
        query += " AND kind = ?"
        params.append(kind)
    query += " ORDER BY transaction_date DESC, id DESC"

    with connect(db_path) as connection:
        rows = connection.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def monthly_summary(
    month: str | None = None, db_path: str | Path | None = None
) -> dict[str, Any]:
    """Return income, expenses, net cash flow and expense totals by category."""
    month = month or date.today().strftime("%Y-%m")
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError as exc:
        raise ValueError("Month must use YYYY-MM format.") from exc

    with connect(db_path) as connection:
        rows = connection.execute(
            """SELECT kind, category, SUM(amount_cents) AS total
               FROM transactions
               WHERE substr(transaction_date, 1, 7) = ?
               GROUP BY kind, category""",
            (month,),
        ).fetchall()

    income = sum(row["total"] for row in rows if row["kind"] == "income")
    expenses = sum(row["total"] for row in rows if row["kind"] == "expense")
    categories = {
        row["category"]: row["total"]
        for row in rows if row["kind"] == "expense"
    }
    return {
        "month": month,
        "income_cents": income,
        "expense_cents": expenses,
        "net_cents": income - expenses,
        "expense_categories": categories,
    }


def delete_transaction(transaction_id: int, db_path: str | Path | None = None) -> bool:
    """Delete a transaction. Return True if a row was deleted."""
    with connect(db_path) as connection:
        cursor = connection.execute("DELETE FROM transactions WHERE id = ?", (transaction_id,))
        return cursor.rowcount > 0


def export_csv(output: str | Path, db_path: str | Path | None = None) -> int:
    """Export all transactions to CSV and return the number exported."""
    rows = list_transactions(db_path=db_path)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "type", "amount", "category", "description", "date"])
        for row in rows:
            writer.writerow([
                row["id"], row["kind"], f'{row["amount_cents"] / 100:.2f}',
                row["category"], row["description"], row["transaction_date"],
            ])
    return len(rows)
