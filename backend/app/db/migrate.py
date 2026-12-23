"""Run `alembic upgrade head` from the app, one process at a time (PostgreSQL advisory lock)."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_direct_engine

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
_LOCK_KEY = 0x0A0D10  # any constant shared by every process of this app


def upgrade_to_head() -> None:
    """Migrate with no statement or lock timeout: an index build may take as long as it needs, and
    a second process waits here until the first has finished."""
    with get_direct_engine().connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": _LOCK_KEY})
        try:
            cfg = Config(str(ALEMBIC_INI))
            cfg.set_main_option("script_location", str(ALEMBIC_INI.parent / "alembic"))
            # Alembic's ini parser reads "%" as interpolation; the URL has it percent-encoded.
            cfg.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))
            command.upgrade(cfg, "head")
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _LOCK_KEY})
