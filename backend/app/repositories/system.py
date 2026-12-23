"""SQL that asks only whether the database answers."""

from __future__ import annotations

from sqlalchemy import Connection, text


def ping(conn: Connection) -> None:
    """One round trip that gives up after two seconds."""
    conn.execute(text("SET LOCAL statement_timeout = 2000"))
    conn.execute(text("SELECT 1"))
