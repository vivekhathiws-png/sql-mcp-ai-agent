"""Read-only SQL validation and execution helpers."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any
import sys

import sqlglot
from sqlglot import exp

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB = BASE_DIR / "data" / "sales.db"
MAX_ROWS = int(os.getenv("MAX_ROWS", "100"))
QUERY_TIMEOUT_SECONDS = float(os.getenv("QUERY_TIMEOUT_SECONDS", "5"))

# SQLite authorizer actions that can change database state or access unsafe features.
DENIED_ACTIONS = {
    sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE,
    sqlite3.SQLITE_ALTER_TABLE, sqlite3.SQLITE_DROP_TABLE,
    sqlite3.SQLITE_CREATE_INDEX, sqlite3.SQLITE_DROP_INDEX,
    sqlite3.SQLITE_CREATE_TABLE, sqlite3.SQLITE_DROP_VIEW,
    sqlite3.SQLITE_CREATE_VIEW, sqlite3.SQLITE_CREATE_TRIGGER,
    sqlite3.SQLITE_DROP_TRIGGER, sqlite3.SQLITE_ATTACH,
    sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA,
    sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_SAVEPOINT,
}

def validate_select(sql: str) -> str:
    """Accept exactly one SELECT statement (including WITH ... SELECT)."""
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("SQL query cannot be empty.")
    if len(sql) > 10_000:
        raise ValueError("SQL query is too long.")

    try:
        statements = sqlglot.parse(sql, read="sqlite")
    except Exception as exc:
        raise ValueError(f"Could not parse SQL: {exc}") from exc

    statements = [statement for statement in statements if statement is not None]
    if len(statements) != 1:
        raise ValueError("Only one SQL statement is allowed.")

    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise ValueError("Only read-only SELECT queries are allowed.")

    # Block SELECT INTO and any nested write/DDL statements.
    forbidden = (
        exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop,
        exp.Alter, exp.Command, exp.Copy, exp.Merge,
    )
    if any(isinstance(node, forbidden) for node in tree.walk()):
        raise ValueError("The query contains a prohibited SQL operation.")

    return tree.sql(dialect="sqlite")



def _authorizer(action, arg1, arg2, database_name, trigger_name):

    if action in DENIED_ACTIONS:
        return sqlite3.SQLITE_DENY

    if action == sqlite3.SQLITE_READ and database_name not in ("main", None):
        return sqlite3.SQLITE_DENY

    return sqlite3.SQLITE_OK


def execute_readonly_query(sql: str, db_path: Path = DEFAULT_DB) -> dict[str, Any]:
    safe_sql = validate_select(sql)
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found at {db_path}. Run seed_db.py first.")

    # mode=ro prevents writes even if a validation/authorizer rule is accidentally missed.
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        conn.set_authorizer(_authorizer)
        deadline = time.monotonic() + QUERY_TIMEOUT_SECONDS
        conn.set_progress_handler(
            lambda: 1 if time.monotonic() > deadline else 0,
            1000,
        )
        cursor = conn.execute(safe_sql)
        columns = [item[0] for item in (cursor.description or [])]
        rows = cursor.fetchmany(MAX_ROWS + 1)
        truncated = len(rows) > MAX_ROWS
        rows = rows[:MAX_ROWS]
        return {
            "columns": columns,
            "rows": [dict(row) for row in rows],
            "row_count": len(rows),
            "truncated": truncated,
            "max_rows": MAX_ROWS,
        }
    finally:
        conn.close()

def get_schema(db_path: Path = DEFAULT_DB) -> str:
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found at {db_path}. Run seed_db.py first.")
    with sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True) as conn:
        tables = conn.execute("""
            SELECT name, sql FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """).fetchall()
        schema = []
        for name, create_sql in tables:
            columns = conn.execute(f'PRAGMA table_info("{name}")').fetchall()
            schema.append({
                "table": name,
                "create_sql": create_sql,
                "columns": [
                    {"name": c[1], "type": c[2], "not_null": bool(c[3]),
                     "primary_key": bool(c[5])}
                    for c in columns
                ],
            })
    return json.dumps(schema, indent=2)
