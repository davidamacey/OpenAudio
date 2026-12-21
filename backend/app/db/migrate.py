"""Run `alembic upgrade head` from the app, one process at a time (PostgreSQL advisory lock)."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.db.session import get_engine

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
_LOCK_KEY = 0x0A0D10  # any constant shared by every process of this app


def upgrade_to_head() -> None:
    engine = get_engine()
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": _LOCK_KEY})
        try:
            cfg = Config(str(ALEMBIC_INI))
            cfg.set_main_option("script_location", str(ALEMBIC_INI.parent / "alembic"))
            cfg.set_main_option("sqlalchemy.url", engine.url.render_as_string(hide_password=False))
            command.upgrade(cfg, "head")
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _LOCK_KEY})
            conn.commit()
