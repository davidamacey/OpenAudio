"""
Database migration utilities.

Runs Alembic migrations automatically on application startup.
"""

import logging
from pathlib import Path

from alembic import command  # type: ignore[attr-defined]
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine

from app.core.config import settings

logger = logging.getLogger(__name__)


def get_alembic_config() -> Config:
    """Get Alembic configuration with correct paths and database URL."""
    # Find alembic.ini relative to backend directory
    backend_dir = Path(__file__).parent.parent.parent
    alembic_ini = backend_dir / "alembic.ini"

    if not alembic_ini.exists():
        raise FileNotFoundError(f"alembic.ini not found at {alembic_ini}")

    config = Config(str(alembic_ini))
    config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)
    # Set script location relative to alembic.ini
    config.set_main_option("script_location", str(backend_dir / "alembic"))
    return config


def run_migrations() -> None:
    """Run database migrations on startup.

    Checks if the database is already at head. If not, runs alembic upgrade head.
    """
    logger.info("Checking database migrations...")

    engine = create_engine(settings.DATABASE_URL)
    config = get_alembic_config()
    script = ScriptDirectory.from_config(config)
    head_rev = script.get_current_head()

    with engine.connect() as conn:
        context = MigrationContext.configure(conn)
        current_rev = context.get_current_revision()

    # Dispose the engine to release all pooled connections before Alembic
    # creates its own connection — prevents deadlock on alembic_version table
    engine.dispose()

    if current_rev == head_rev:
        logger.info("Database already at head, no migrations needed")
    else:
        if current_rev:
            logger.info(f"Current migration version: {current_rev}, upgrading to head...")
        else:
            logger.info("No migration version found, running full migration...")
        command.upgrade(config, "head")

    logger.info("Database migrations complete")
