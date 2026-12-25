"""The SQL a revision emits, rendered offline (`alembic upgrade --sql`; no database): an index on
the live `jobs` table is built and dropped CONCURRENTLY, outside the migration's transaction, new
before old, so no write to `jobs` waits while it is built (PostgreSQL "CREATE INDEX": CONCURRENTLY
takes no lock that blocks inserts, updates or deletes, and cannot run in a transaction block); and
the enum types made again without fake-voice detection, with the values added since, hold exactly the
application's values."""

from __future__ import annotations

import io
import re

import pytest
from alembic import command
from alembic.config import Config

from app.db.enums import JobKind, Layer, ModelTask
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


REMOVAL = "0003_job_children_order:0004_remove_synthetic"
RESTORE = "0004_remove_synthetic:0003_job_children_order"


def _types_made(statements: list[str]) -> dict[str, list[str]]:
    made = (re.fullmatch(r"CREATE TYPE (\w+) AS ENUM \((.*)\)", s) for s in statements)
    return {m[1]: re.findall(r"'(\w+)'", m[2]) for m in made if m}


ENGINE_RUNS = "0004_remove_synthetic:0005_engine_runs"
SOUND_QUALITY = "0008_recording_loudness:0009_sound_quality"
# In the database since 0005, in the application with the handler of each (apps-45, apps-49).
WITHOUT_HANDLER = ["find_sound"]


def _values_added() -> dict[str, list[str]]:
    added: dict[str, list[str]] = {}
    for s in _statements("upgrade", ENGINE_RUNS) + _statements("upgrade", SOUND_QUALITY):
        if m := re.fullmatch(r"ALTER TYPE (\w+) ADD VALUE IF NOT EXISTS '(\w+)'", s):
            added.setdefault(m[1], []).append(m[2])
    return added


def test_the_types_made_again_hold_the_values_of_the_application() -> None:
    made = _types_made(_statements("upgrade", REMOVAL))
    added = _values_added()
    assert {name: values + added[name] for name, values in made.items()} == {
        "model_task": [m.value for m in ModelTask],
        "annotation_layer": [m.value for m in Layer],
        "job_kind": [m.value for m in JobKind] + WITHOUT_HANDLER,
    }


@pytest.mark.parametrize("revision", [ENGINE_RUNS, SOUND_QUALITY])
def test_the_engine_values_are_added_before_the_transaction(revision: str) -> None:
    statements = _statements("upgrade", revision)
    added = [i for i, s in enumerate(statements) if " ADD VALUE " in s]
    opened = [i for i, s in enumerate(statements) if s == "BEGIN"]
    closed = [i for i, s in enumerate(statements) if s == "COMMIT"]
    assert added
    # Alembic opens a transaction, closes it for the block, and opens the one of the tables after it.
    assert opened[0] < closed[0] < min(added) <= max(added) < opened[1] < closed[1]


def test_the_removal_is_one_transaction_that_locks_before_it_changes_rows() -> None:
    statements = _statements("upgrade", REMOVAL)
    assert [s for s in statements if s in ("BEGIN", "COMMIT")] == ["BEGIN", "COMMIT"]
    assert statements[1].startswith("LOCK TABLE ")
    locked = set(re.findall(r"\w+", statements[1].removeprefix("LOCK TABLE ")))
    altered = {m[1] for s in statements if (m := re.match(r"ALTER TABLE (\w+) ", s))}
    assert altered and altered <= locked


def test_the_downgrade_puts_back_the_old_values_and_an_empty_column() -> None:
    statements = _statements("downgrade", RESTORE)
    made = _types_made(statements)
    added = _values_added()
    for name, value, enum in (
        ("model_task", "antispoof", ModelTask),
        ("annotation_layer", "synthetic", Layer),
        ("job_kind", "synthetic", JobKind),
    ):
        assert value in made[name]
        assert [v for v in made[name] if v != value] == [
            m.value for m in enum if m.value not in added[name]
        ]
    assert "ALTER TABLE speakers ADD COLUMN synthetic_score REAL" in statements
