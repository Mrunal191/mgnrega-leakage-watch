"""SQLite helpers. Tables are written by pandas (to_sql) during the pipeline run."""
import sqlite3
from contextlib import contextmanager

import pandas as pd

from .config import DB_PATH


def connect(path=None) -> sqlite3.Connection:
    p = path or DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


@contextmanager
def session(path=None):
    con = connect(path)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def query(sql: str, params=(), path=None) -> list[dict]:
    with session(path) as con:
        return [dict(r) for r in con.execute(sql, params).fetchall()]


def query_one(sql: str, params=(), path=None) -> dict | None:
    rows = query(sql, params, path)
    return rows[0] if rows else None


def read_df(sql: str, params=(), path=None) -> pd.DataFrame:
    with session(path) as con:
        return pd.read_sql_query(sql, con, params=params)


def write_tables(tables: dict[str, pd.DataFrame], path=None) -> None:
    with session(path) as con:
        for name, df in tables.items():
            df.to_sql(name, con, if_exists="replace", index=False)


def table_exists(name: str, path=None) -> bool:
    return query_one("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,), path) is not None


APP_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,       -- worker | work | ring
    entity_id TEXT NOT NULL,
    title TEXT,
    district TEXT, block TEXT, panchayat TEXT,
    risk REAL,
    amount_at_risk REAL,
    status TEXT NOT NULL DEFAULT 'Open',   -- Open | Under Verification | Confirmed | Dismissed
    assigned_to TEXT,
    remarks TEXT,
    created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS case_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT, at TEXT, by_user TEXT, status TEXT, remarks TEXT
);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, username TEXT, created_at TEXT);
"""


def ensure_app_tables(path=None) -> None:
    with session(path) as con:
        con.executescript(APP_TABLES_SQL)
