"""Unified persistence layer for NOVA – AI Voice Assistant.

Supports Neon PostgreSQL via psycopg 3 when DATABASE_URL is configured,
with automatic fallback to SQLite for local macOS/offline development.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

logger = logging.getLogger("nova.database")

try:
    import psycopg
    from psycopg.rows import dict_row

    HAS_PSYCOPG = True
except ImportError:
    HAS_PSYCOPG = False
    logger.info("psycopg 3 not installed; PostgreSQL support disabled.")

DEFAULT_DB_PATH = "nova_assistant.db"


def is_postgres_configured(database_url: str | None = None) -> bool:
    """Return True if a PostgreSQL connection URL is configured and psycopg is available."""
    url = database_url or os.getenv("DATABASE_URL")
    return bool(url and url.strip() and HAS_PSYCOPG)


def get_storage_engine(
    database_url: str | None = None,
) -> str:
    """Return human-readable active database engine name."""
    return "PostgreSQL" if is_postgres_configured(database_url) else "SQLite"


def resolve_db_path(db_path: str | None = None) -> str:
    """Return the configured SQLite database file path."""
    if db_path:
        return db_path
    return os.getenv("NOVA_DB_PATH", DEFAULT_DB_PATH)


def resolve_database_url(database_url: str | None = None) -> str:
    """Return the cleaned PostgreSQL connection URL."""
    url = (database_url or os.getenv("DATABASE_URL") or "").strip()
    return url


@contextmanager
def get_sqlite_connection(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with row mapping and automatic transaction management."""
    resolved_path = resolve_db_path(db_path)
    parent_dir = os.path.dirname(os.path.abspath(resolved_path))
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    conn = sqlite3.connect(resolved_path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def get_pg_connection(database_url: str | None = None) -> Iterator[Any]:
    """Open a psycopg 3 connection to Neon PostgreSQL."""
    if not HAS_PSYCOPG:
        raise RuntimeError("psycopg 3 is required for PostgreSQL connections.")

    conn_str = resolve_database_url(database_url)
    if not conn_str:
        raise ValueError("DATABASE_URL is not configured.")

    conn = psycopg.connect(conn_str, row_factory=dict_row)
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(
    db_path: str | None = None,
    database_url: str | None = None,
) -> None:
    """Initialize tables and indexes in PostgreSQL or SQLite."""
    if is_postgres_configured(database_url):
        logger.info("Initializing Neon PostgreSQL schema...")
        with get_pg_connection(database_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS messages (
                        id BIGSERIAL PRIMARY KEY,
                        session_id VARCHAR(64) NOT NULL DEFAULT 'default',
                        role VARCHAR(16) NOT NULL CHECK(role IN ('user', 'assistant')),
                        content TEXT NOT NULL,
                        intent VARCHAR(32) NOT NULL DEFAULT 'chat',
                        metadata_json TEXT NOT NULL DEFAULT '{}',
                        created_at TEXT NOT NULL
                    );
                    """
                )
                cur.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_messages_session_id
                    ON messages (session_id, id);
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS assistant_state (
                        session_id VARCHAR(64) PRIMARY KEY,
                        pending_action TEXT,
                        updated_at TEXT NOT NULL
                    );
                    """
                )
            conn.commit()
    else:
        logger.info("Initializing SQLite schema at %s...", resolve_db_path(db_path))
        with get_sqlite_connection(db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL DEFAULT 'default',
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    intent TEXT NOT NULL DEFAULT 'chat',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_messages_session_id
                ON messages (session_id, id)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS assistant_state (
                    session_id TEXT PRIMARY KEY,
                    pending_action TEXT,
                    updated_at TEXT NOT NULL
                )
                """
            )


def _utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _row_to_dict(row: Any) -> dict[str, Any]:
    """Normalize row from SQLite or psycopg into a standard dict."""
    if row is None:
        return {}
    if hasattr(row, "keys"):
        return {k: row[k] for k in row.keys()}
    if isinstance(row, dict):
        return dict(row)
    return dict(row)


def _normalize_message(row_dict: dict[str, Any]) -> dict[str, Any]:
    """Convert raw message dictionary into JSON-serializable message object."""
    raw_meta = row_dict.get("metadata_json")
    if isinstance(raw_meta, str):
        try:
            metadata = json.loads(raw_meta or "{}")
        except json.JSONDecodeError:
            metadata = {}
    elif isinstance(raw_meta, dict):
        metadata = raw_meta
    else:
        metadata = {}

    created_at = row_dict.get("created_at")
    if isinstance(created_at, datetime):
        created_at = created_at.isoformat()
    elif created_at is not None:
        created_at = str(created_at)
    else:
        created_at = _utc_now_iso()

    return {
        "id": row_dict.get("id"),
        "session_id": row_dict.get("session_id"),
        "role": row_dict.get("role"),
        "content": row_dict.get("content"),
        "intent": row_dict.get("intent"),
        "metadata": metadata,
        "created_at": created_at,
    }


def save_message(
    role: str,
    content: str,
    intent: str = "chat",
    metadata: dict[str, Any] | None = None,
    session_id: str = "default",
    db_path: str | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    """Persist a message and return the saved record."""
    if role not in ("user", "assistant"):
        raise ValueError(f"Unsupported role: {role}")

    created_at = _utc_now_iso()
    metadata_json = json.dumps(metadata or {})

    if is_postgres_configured(database_url):
        with get_pg_connection(database_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO messages (session_id, role, content, intent, metadata_json, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id, session_id, role, content, intent, metadata_json, created_at
                    """,
                    (session_id, role, content, intent, metadata_json, created_at),
                )
                row = cur.fetchone()
            conn.commit()
            return _normalize_message(_row_to_dict(row))
    else:
        with get_sqlite_connection(db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO messages (session_id, role, content, intent, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (session_id, role, content, intent, metadata_json, created_at),
            )
            row_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM messages WHERE id = ?", (row_id,)).fetchone()
            return _normalize_message(_row_to_dict(row))


def get_history(
    session_id: str = "default",
    limit: int = 100,
    db_path: str | None = None,
    database_url: str | None = None,
) -> list[dict[str, Any]]:
    """Return saved chat messages for a specific session in chronological order."""
    safe_limit = max(1, min(int(limit), 500))

    if is_postgres_configured(database_url):
        with get_pg_connection(database_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT * FROM (
                        SELECT * FROM messages
                        WHERE session_id = %s
                        ORDER BY id DESC
                        LIMIT %s
                    ) sub
                    ORDER BY id ASC
                    """,
                    (session_id, safe_limit),
                )
                rows = cur.fetchall()
                return [_normalize_message(_row_to_dict(r)) for r in rows]
    else:
        with get_sqlite_connection(db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM (
                    SELECT * FROM messages
                    WHERE session_id = ?
                    ORDER BY id DESC
                    LIMIT ?
                ) sub
                ORDER BY id ASC
                """,
                (session_id, safe_limit),
            ).fetchall()
            return [_normalize_message(_row_to_dict(r)) for r in rows]


def get_recent_context(
    session_id: str = "default",
    limit: int = 12,
    db_path: str | None = None,
    database_url: str | None = None,
) -> list[dict[str, str]]:
    """Return recent conversation turns formatted for Gemini context."""
    messages = get_history(
        session_id=session_id,
        limit=limit,
        db_path=db_path,
        database_url=database_url,
    )
    return [{"role": msg["role"], "content": msg["content"]} for msg in messages]


def clear_history(
    session_id: str | None = "default",
    db_path: str | None = None,
    database_url: str | None = None,
) -> int:
    """Delete chat history and clear pending state for a session; return deleted count."""
    if is_postgres_configured(database_url):
        with get_pg_connection(database_url) as conn:
            with conn.cursor() as cur:
                if session_id is None:
                    cur.execute("DELETE FROM messages")
                    count = cur.rowcount
                    cur.execute("DELETE FROM assistant_state")
                else:
                    cur.execute("DELETE FROM messages WHERE session_id = %s", (session_id,))
                    count = cur.rowcount
                    cur.execute(
                        "DELETE FROM assistant_state WHERE session_id = %s",
                        (session_id,),
                    )
            conn.commit()
            return int(count)
    else:
        with get_sqlite_connection(db_path) as conn:
            if session_id is None:
                cursor = conn.execute("DELETE FROM messages")
                conn.execute("DELETE FROM assistant_state")
            else:
                cursor = conn.execute(
                    "DELETE FROM messages WHERE session_id = ?", (session_id,)
                )
                conn.execute(
                    "DELETE FROM assistant_state WHERE session_id = ?", (session_id,)
                )
            return int(cursor.rowcount)


def get_pending_action(
    session_id: str = "default",
    db_path: str | None = None,
    database_url: str | None = None,
) -> str | None:
    """Return the pending multi-turn action for the session, if any."""
    if is_postgres_configured(database_url):
        with get_pg_connection(database_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT pending_action FROM assistant_state WHERE session_id = %s",
                    (session_id,),
                )
                row = cur.fetchone()
                return row["pending_action"] if row else None
    else:
        with get_sqlite_connection(db_path) as conn:
            row = conn.execute(
                "SELECT pending_action FROM assistant_state WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return row["pending_action"] if row else None


def set_pending_action(
    action: str | None,
    session_id: str = "default",
    db_path: str | None = None,
    database_url: str | None = None,
) -> None:
    """Set or clear the pending multi-turn action for the session."""
    updated_at = _utc_now_iso()
    if is_postgres_configured(database_url):
        with get_pg_connection(database_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO assistant_state (session_id, pending_action, updated_at)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (session_id) DO UPDATE SET
                        pending_action = EXCLUDED.pending_action,
                        updated_at = EXCLUDED.updated_at
                    """,
                    (session_id, action, updated_at),
                )
            conn.commit()
    else:
        with get_sqlite_connection(db_path) as conn:
            conn.execute(
                """
                INSERT INTO assistant_state (session_id, pending_action, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    pending_action = excluded.pending_action,
                    updated_at = excluded.updated_at
                """,
                (session_id, action, updated_at),
            )
