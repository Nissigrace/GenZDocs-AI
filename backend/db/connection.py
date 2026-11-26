from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator

import psycopg2
from psycopg2.extras import RealDictCursor

from backend.config import DATABASE_URL

SCHEMA_PATH = Path(__file__).resolve().parent / "models.sql"


@contextmanager
def get_db_connection() -> Iterator[Any]:
    """Yield an open PostgreSQL connection and commit/rollback cleanly."""
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def check_postgres_status() -> Dict[str, Any]:
    """Verify PostgreSQL connectivity for /api/health."""
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                cur.fetchone()
        return {"postgres_online": True, "message": "PostgreSQL connected."}
    except Exception as exc:
        return {"postgres_online": False, "message": f"PostgreSQL error: {exc}"}


def init_db() -> None:
    """Create PostgreSQL tables from models.sql and ensure default user exists."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
            # Ensure default local user (id=1) exists for immediate workspace use
            cur.execute(
                """
                INSERT INTO users (name, email, theme)
                SELECT %s, %s, %s
                WHERE NOT EXISTS (SELECT 1 FROM users);
                """,
                ("Nissi Grace", "nissi@genzdocs.local", "dark"),
            )
