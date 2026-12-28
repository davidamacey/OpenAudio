"""Revision 0010: the 0.3 that every save and every job wrote down by default is no longer a person's choice."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
from alembic import command
from sqlalchemy.orm import Session

from app.jobs.params import AnalyzeParams, BatchParams
from app.schemas.recordings import AnalyzeRequest
from app.services import analysis_defaults
from tests.db.conftest import alembic_config
from tests.db.old_database import Old, database_at

pytestmark = pytest.mark.db

BEFORE, HERE = "0009_sound_quality", "0010_event_threshold"


@pytest.fixture
def old(database_url: str) -> Iterator[Old]:
    with database_at(database_url, BEFORE) as database:
        yield database


def options(threshold: float | None) -> dict[str, Any]:
    return {"language": "de", "event_threshold": threshold, "vad_threshold": 0.3}


def save(old: Old, value: dict[str, Any], key: str = "analysis") -> None:
    old.one(
        "INSERT INTO settings (key, value) VALUES (:key, CAST(:value AS jsonb)) RETURNING key",
        key=key,
        value=json.dumps(value),
    )


def saved(old: Old, key: str = "analysis") -> dict[str, Any]:
    return old.one("SELECT value FROM settings WHERE key = :key", key=key)


@pytest.mark.parametrize(
    ("before", "after"), [(0.3, None), (0.30, None), (0.35, 0.35), (0.25, 0.25), (0.0, 0.0)]
)
def test_only_the_old_default_leaves_the_settings(
    old: Old, database_url: str, before: float, after: float | None
) -> None:
    save(old, {"auto_analyze": False, "steps": ["events"], "options": options(before)})
    save(old, {"options": options(0.3)}, key="another")
    old.upgrade(HERE)
    assert saved(old) == {"auto_analyze": False, "steps": ["events"], "options": options(after)}
    assert saved(old, "another") == {"options": options(0.3)}
    with Session(old.engine) as db:
        assert analysis_defaults.load(db).options.event_threshold == after
    # The older application cannot read a threshold that is null.
    command.downgrade(alembic_config(database_url), BEFORE)
    assert saved(old)["options"] == options(before)


def test_settings_without_options_stay_as_they_are(old: Old) -> None:
    save(old, {"auto_analyze": False})
    old.upgrade(HERE)
    assert saved(old) == {"auto_analyze": False}


def test_a_job_that_may_still_run_loses_it_and_a_finished_one_keeps_what_it_was_asked(
    old: Old, database_url: str
) -> None:
    step = {"steps": ["events"], "options": options(0.3)}
    batch = {"operation": "analyze", "params": step, "recording_ids": [], "recordings": "listed"}
    clean = {"strength": 0.3}
    open_ = [old.job("analyze", step, status=s) for s in ("failed", "cancelled", "queued")]
    many = old.job("batch", batch, status="failed")
    chosen = old.job("analyze", step | {"options": options(0.4)}, status="failed")
    done = old.job("analyze", step, status="succeeded")
    other = old.job("enhance", clean, status="failed")
    old.upgrade(HERE)
    for job in open_:
        assert old.params(job) == step | {"options": options(None)}
        assert AnalyzeParams.model_validate(old.params(job)).options.event_threshold is None
    asked = AnalyzeRequest.model_validate(BatchParams.model_validate(old.params(many)).params)
    assert asked.options is not None and asked.options.event_threshold is None
    assert old.params(chosen)["options"] == options(0.4)
    assert old.params(done) == step and old.params(other) == clean

    # Asked for since, with the saved options: the older application knows no null there either.
    newer = old.job("batch", batch | {"params": {"steps": ["events"], "options": None}})
    ended = old.job("analyze", step | {"options": options(None)}, status="succeeded")
    command.downgrade(alembic_config(database_url), BEFORE)
    for job in (*open_, done, ended):
        assert old.params(job) == step
    assert old.params(many) == batch
    assert old.params(newer) == batch | {"params": {"steps": ["events"]}}
