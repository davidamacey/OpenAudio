"""The SQL a revision emits, rendered offline (`alembic upgrade --sql`; no database): an index on
the live `jobs` table is built and dropped CONCURRENTLY, outside the migration's transaction, new
before old, so no write to `jobs` waits while it is built (PostgreSQL "CREATE INDEX": CONCURRENTLY
takes no lock that blocks inserts, updates or deletes, and cannot run in a transaction block)."""

from __future__ import annotations

import io
import re

from alembic import command
from alembic.config import Config

from tests.db.conftest import ALEMBIC_INI

OFFLINE_URL = "postgresql+psycopg://openaudio@offline/openaudio_test"


def _statements(direction: str, revisions: str) -> list[str]:
    """The statements `alembic <direction> <revisions> --sql` prints, comments left out."""
    out = io.StringIO()
    cfg = Config(str(ALEMBIC_INI), output_buffer=out)
    cfg.set_main_option("script_location", str(ALEMBIC_INI.parent / "alembic"))
    cfg.set_main_option("sqlalchemy.url", OFFLINE_URL)
    getattr(command, direction)(cfg, revisions, sql=True)
    lines = [line for line in out.getvalue().splitlines() if not line.startswith("--")]
    return [" ".join(s.split()) for s in "\n".join(lines).split(";") if s.strip()]


def _index_statements(statements: list[str]) -> list[str]:
    return [s for s in statements if re.search(r"\b(CREATE|DROP) INDEX\b", s)]


def test_the_children_index_is_swapped_concurrently_outside_a_transaction() -> None:
    statements = _statements("upgrade", "0002_understanding:0003_job_children_order")
    swaps = _index_statements(statements)
    assert swaps == [
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_jobs_parent_job_id_id ON jobs (parent_job_id, id)",
        "DROP INDEX CONCURRENTLY IF EXISTS ix_jobs_parent_job_id",
    ]
    for swap in swaps:
        before = statements[: statements.index(swap)]
        opened = max((i for i, s in enumerate(before) if s == "BEGIN"), default=-1)
        closed = max((i for i, s in enumerate(before) if s == "COMMIT"), default=-1)
        assert closed > opened, f"{swap!r} runs inside a transaction"


def test_the_downgrade_puts_the_old_index_back_the_same_way() -> None:
    statements = _statements("downgrade", "0003_job_children_order:0002_understanding")
    swaps = _index_statements(statements)
    assert swaps == [
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_jobs_parent_job_id ON jobs (parent_job_id)",
        "DROP INDEX CONCURRENTLY IF EXISTS ix_jobs_parent_job_id_id",
    ]
