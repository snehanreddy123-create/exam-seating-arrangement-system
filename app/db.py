"""Unified database access layer supporting MySQL (primary) and SQLite (fallback).

Queries throughout the application use ``%s`` placeholders (MySQL/PyMySQL style)
and are converted to ``?`` transparently when running against SQLite.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Optional

from flask import Flask, current_app, g

logger = logging.getLogger(__name__)

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent


def _mysql_driver():
    """Return pymysql module if installed, otherwise None."""
    try:
        import pymysql
        import pymysql.cursors

        return pymysql
    except ImportError:
        return None


def _connect_mysql(cfg: dict[str, Any]):
    pymysql = _mysql_driver()
    if pymysql is None:
        raise RuntimeError(
            "PyMySQL is not installed. Run `pip install PyMySQL` or set DB_BACKEND=sqlite."
        )
    return pymysql.connect(
        host=cfg["MYSQL_HOST"],
        port=int(cfg["MYSQL_PORT"]),
        user=cfg["MYSQL_USER"],
        password=cfg["MYSQL_PASSWORD"],
        database=cfg["MYSQL_DATABASE"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


def _connect_sqlite(cfg: dict[str, Any]):
    db_path = Path(cfg["SQLITE_PATH"])
    if not db_path.is_absolute():
        db_path = PROJECT_DIR / db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def resolve_backend(app: Flask) -> str:
    """Resolve active database backend ('mysql' or 'sqlite')."""
    requested = app.config.get("DB_BACKEND", "auto").lower()
    if requested == "sqlite":
        return "sqlite"
    if requested == "mysql":
        return "mysql"

    # 'auto': prefer MySQL when driver & server are reachable, else fall back to SQLite.
    if _mysql_driver() is not None:
        try:
            conn = _connect_mysql(app.config)
            conn.close()
            return "mysql"
        except Exception as exc:  # pragma: no cover - environment dependent
            logger.info("MySQL unavailable (%s); falling back to SQLite for local mode.", exc)
    return "sqlite"


def get_backend() -> str:
    return current_app.config["ACTIVE_DB_BACKEND"]


def _adapt_sql(sql: str, backend: str) -> str:
    if backend == "sqlite":
        return sql.replace("%s", "?")
    return sql


def _row_to_dict(row: Any) -> dict[str, Any]:
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    return dict(row)


def _normalize_value(value: Any) -> Any:
    """Convert MySQL date/time/timedelta objects to clean JSON-safe strings."""
    import datetime as dt

    if isinstance(value, dt.datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, dt.time):
        return value.strftime("%H:%M")
    if isinstance(value, dt.timedelta):
        total_seconds = int(value.total_seconds())
        hours, rem = divmod(total_seconds, 3600)
        minutes = rem // 60
        return f"{hours:02d}:{minutes:02d}"
    return value


def normalize_row(row: Optional[Any]) -> Optional[dict[str, Any]]:
    if row is None:
        return None
    raw = _row_to_dict(row)
    return {k: _normalize_value(v) for k, v in raw.items()}


def get_db():
    if "db_conn" not in g:
        backend = get_backend()
        if backend == "mysql":
            g.db_conn = _connect_mysql(current_app.config)
        else:
            g.db_conn = _connect_sqlite(current_app.config)
    return g.db_conn


def close_db(_exc: Optional[BaseException] = None) -> None:
    conn = g.pop("db_conn", None)
    if conn is not None:
        conn.close()


def query_all(sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
    backend = get_backend()
    conn = get_db()
    adapted = _adapt_sql(sql, backend)
    cur = conn.cursor()
    cur.execute(adapted, tuple(params))
    rows = cur.fetchall()
    cur.close()
    return [normalize_row(r) for r in rows]  # type: ignore[misc]


def query_one(sql: str, params: Iterable[Any] = ()) -> Optional[dict[str, Any]]:
    backend = get_backend()
    conn = get_db()
    adapted = _adapt_sql(sql, backend)
    cur = conn.cursor()
    cur.execute(adapted, tuple(params))
    row = cur.fetchone()
    cur.close()
    return normalize_row(row)


def execute(sql: str, params: Iterable[Any] = (), commit: bool = True) -> int:
    """Execute INSERT/UPDATE/DELETE and return lastrowid (or rowcount for updates)."""
    backend = get_backend()
    conn = get_db()
    adapted = _adapt_sql(sql, backend)
    cur = conn.cursor()
    cur.execute(adapted, tuple(params))
    if commit:
        conn.commit()
    last_id = getattr(cur, "lastrowid", None)
    rowcount = cur.rowcount
    cur.close()
    if sql.strip().upper().startswith("INSERT"):
        return int(last_id or 0)
    return int(rowcount or 0)


def execute_many(sql: str, seq_of_params: list[tuple[Any, ...]], commit: bool = True) -> int:
    backend = get_backend()
    conn = get_db()
    adapted = _adapt_sql(sql, backend)
    cur = conn.cursor()
    cur.executemany(adapted, seq_of_params)
    if commit:
        conn.commit()
    rowcount = cur.rowcount
    cur.close()
    return int(rowcount or 0)


def commit() -> None:
    get_db().commit()


def rollback() -> None:
    conn = g.get("db_conn")
    if conn is not None:
        conn.rollback()


def init_schema(app: Flask) -> None:
    """Create schema tables and views for the active backend."""
    backend = app.config["ACTIVE_DB_BACKEND"]
    if backend == "sqlite":
        conn = _connect_sqlite(app.config)
        schema_sql = (APP_DIR / "schema_sqlite.sql").read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        conn.commit()
        conn.close()
    else:
        schema_path = PROJECT_DIR / "database" / "schema.sql"
        conn = _connect_mysql(app.config)
        cur = conn.cursor()
        sql_text = schema_path.read_text(encoding="utf-8")
        for statement in sql_text.split(";"):
            stmt = statement.strip()
            if not stmt:
                continue
            upper = stmt.upper()
            if upper.startswith("CREATE DATABASE") or upper.startswith("USE "):
                continue
            cur.execute(stmt)
        conn.commit()
        cur.close()
        conn.close()


def init_app(app: Flask) -> None:
    app.config["ACTIVE_DB_BACKEND"] = resolve_backend(app)
    app.teardown_appcontext(close_db)
    init_schema(app)
