"""A database at an older revision with rows in it, for tests of what a migration does to them. The rows
are written in plain SQL, because the models only know the newest schema."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from alembic import command
from sqlalchemy import Engine, create_engine, text

from app.db.session import get_engine, get_worker_engine
from tests.db.conftest import alembic_config


@dataclass
class Old:
    """A database at an older revision, to fill with SQL, then `upgrade()`."""

    engine: Engine
    upgrade: Callable[..., None]

    def one(self, sql: str, **values: Any) -> Any:
        with self.engine.begin() as conn:
            return conn.execute(text(sql), values).scalar_one()

    def all(self, sql: str, **values: Any) -> list[Any]:
        with self.engine.connect() as conn:
            return list(conn.execute(text(sql), values).scalars())

    def recording(self, status: str = "ready") -> int:
        return self.one(
            "INSERT INTO recordings (name, origin, source_sha256, status) "
            "VALUES ('r', 'upload', :sha, CAST(:status AS recording_status)) RETURNING id",
            sha=uuid.uuid4().hex * 2,
            status=status,
        )

    def job(
        self,
        kind: str,
        params: dict[str, Any],
        *,
        rec: int | None = None,
        parent: int | None = None,
        status: str = "failed",
        sent: bool = False,
        summary: str | None = None,
    ) -> int:
        """`sent`: its message went to the broker (a queued step of a chain waits without one)."""
        return self.one(
            "INSERT INTO jobs (kind, status, params, recording_id, parent_job_id, celery_id, "
            "started_at, summary) VALUES (CAST(:kind AS job_kind), CAST(:status AS job_status), "
            "CAST(:params AS jsonb), :rec, :parent, :celery_id, "
            "CASE WHEN :status IN ('running', 'cancelling') THEN now() END, :summary) RETURNING id",
            kind=kind,
            status=status,
            params=json.dumps(params),
            rec=rec,
            parent=parent,
            celery_id=str(uuid.uuid4()) if sent else None,
            summary=summary,
        )

    def run(self, rec: int, task: str) -> int:
        version = self.one(
            "INSERT INTO model_versions (model_key, revision, task) "
            "VALUES (:key, 'r1', CAST(:task AS model_task)) RETURNING id",
            key=f"{task}-{uuid.uuid4()}",
            task=task,
        )
        return self.one(
            "INSERT INTO analysis_runs (recording_id, kind, model_version_id, status, is_current) "
            "VALUES (:rec, CAST(:task AS model_task), :version, 'succeeded', true) RETURNING id",
            rec=rec,
            task=task,
            version=version,
        )

    def note(self, rec: int, run: int | None, layer: str, source: str, label: str | None) -> int:
        return self.one(
            "INSERT INTO annotations (recording_id, run_id, layer, source, start_s, end_s, label, "
            "attrs) VALUES (:rec, :run, CAST(:layer AS annotation_layer), "
            "CAST(:source AS annotation_source), 1, 2, :label, "
            """'{"hint": "Possibly synthetic voice", "mine": 1}') RETURNING id""",
            rec=rec,
            run=run,
            layer=layer,
            source=source,
            label=label,
        )

    def params(self, job: int) -> dict[str, Any]:
        return self.one("SELECT params FROM jobs WHERE id = :id", id=job)

    def status(self, job: int) -> str:
        return self.one("SELECT status::text FROM jobs WHERE id = :id", id=job)

    def public_id(self, job: int) -> UUID:
        return self.one("SELECT public_id FROM jobs WHERE id = :id", id=job)


@contextmanager
def database_at(database_url: str, revision: str) -> Iterator[Old]:
    cfg = alembic_config(database_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, revision)
    engine = create_engine(database_url)
    try:
        yield Old(engine, lambda revision="head": command.upgrade(cfg, revision))
    finally:
        engine.dispose()
        # An emptied database at head, whatever state the test left.
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
        # The application's connections may hold plans prepared for the tables of before.
        for application in (get_engine, get_worker_engine):
            application().dispose()
