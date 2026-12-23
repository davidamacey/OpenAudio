"""Storing a run's matches while the library changes: the recordings the rows name are locked first,
and rows naming one that was deleted meanwhile are dropped instead of breaking the foreign key.
The same against PostgreSQL is in tests/db/test_match_races.py."""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.repositories import matches


class _Session:
    """Holds the recordings that still exist; records every statement and inserted row."""

    def __init__(self, existing: list[int]) -> None:
        self.existing = existing
        self.statements: list[str] = []
        self.inserted: list[dict[str, Any]] = []

    def _record(self, statement: Any) -> None:
        self.statements.append(str(statement.compile(dialect=postgresql.dialect())))

    def scalars(self, statement: Any) -> list[int]:
        self._record(statement)
        return self.existing

    def execute(self, statement: Any, rows: list[dict[str, Any]] | None = None) -> None:
        self._record(statement)
        self.inserted += rows or []


def _pair(a: int, b: int) -> list[dict[str, Any]]:
    return [
        {"recording_id": a, "other_recording_id": b},
        {"recording_id": b, "other_recording_id": a},
    ]


def test_rows_naming_a_deleted_recording_are_dropped() -> None:
    db = _Session(existing=[1, 2])
    matches.replace_for(cast(Session, db), 1, 9, [*_pair(1, 2), *_pair(1, 3)])
    assert [(r["recording_id"], r["other_recording_id"]) for r in db.inserted] == [(1, 2), (2, 1)]


def test_the_named_recordings_are_locked_before_any_match_row() -> None:
    """Before the delete too: a delete of one of them holds its row and then cascades to these."""
    db = _Session(existing=[1, 2])
    matches.replace_for(cast(Session, db), 1, 9, _pair(1, 2))
    lock = db.statements[0]
    assert "FROM recordings" in lock and "ORDER BY recordings.id" in lock
    assert lock.rstrip().endswith("FOR NO KEY UPDATE")
    assert db.statements[1].startswith("DELETE FROM recording_matches")
