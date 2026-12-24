"""What 0007 does to people who are there, and what its way back leaves an older application."""

from __future__ import annotations

import json
from collections.abc import Iterator

import pytest
from alembic import command

from tests.db import factories
from tests.db.conftest import alembic_config
from tests.db.old_database import Old, database_at

pytestmark = pytest.mark.db

BEFORE, HERE = "0006_score_declaration", "0007_engine_speech"


@pytest.fixture
def old(database_url: str) -> Iterator[Old]:
    with database_at(database_url, BEFORE) as database:
        yield database


def _person(old: Old, name: str, runs: list[int]) -> int:
    vector = json.dumps(factories.unit(0))
    who = old.one(
        "INSERT INTO identities (name, notes, centroid) "
        "VALUES (:name, 'a note', CAST(:v AS vector)) RETURNING id",
        name=name,
        v=vector,
    )
    for run in runs:
        old.one(
            "INSERT INTO speakers (recording_id, run_id, local_label, identity_id, embedding) "
            "SELECT recording_id, id, :label, :who, CAST(:v AS vector) FROM analysis_runs "
            "WHERE id = :run RETURNING id",
            label=f"{name} {run}",
            who=who,
            v=vector,
            run=run,
        )
    return who


def _known(old: Old) -> dict[str, bool]:
    rows = old.all(
        "SELECT jsonb_build_array(name, centroid IS NOT NULL) FROM identities ORDER BY id"
    )
    return dict(rows)


def test_a_centroid_of_one_model_stays_and_a_mix_goes(old: Old) -> None:
    first, second = (old.run(old.recording(), "diarization") for _ in range(2))
    _person(old, "one", [first])
    _person(old, "mixed", [first, second])
    _person(old, "nobody", [])
    old.upgrade()
    assert _known(old) == {"one": True, "mixed": False, "nobody": False}
    assert old.all(
        "SELECT i.voice_space_id = r.model_version_id FROM identities i, analysis_runs r "
        "WHERE i.name = 'one' AND r.id = :run",
        run=first,
    ) == [True]
    assert old.all("SELECT DISTINCT notes FROM identities") == ["a note"]
    assert old.all("SELECT count(*) FROM speakers WHERE identity_id IS NOT NULL") == [3]


def test_down_leaves_what_an_older_application_can_read(old: Old, database_url: str) -> None:
    rec = old.recording()
    old.upgrade(HERE)
    model = old.one(
        "INSERT INTO model_versions (model_key, revision, task) "
        "VALUES ('speakrs', '1', 'diarization') RETURNING id"
    )
    done = old.one(
        "INSERT INTO analysis_runs (recording_id, kind, model_version_id, slot, slot_state, "
        "engine_version, is_current) VALUES (:rec, 'diarization', :model, 'diarization', 'done', "
        "'1', true) RETURNING id",
        rec=rec,
        model=model,
    )
    old.one(
        "INSERT INTO analysis_runs (recording_id, kind, slot, slot_state, slot_reason, "
        "engine_version) VALUES (:rec, 'transcription', 'transcription', 'skipped', 'paused', '1') "
        "RETURNING id",
        rec=rec,
    )
    old.one(
        "INSERT INTO settings (key, value) VALUES ('analysis', CAST(:value AS jsonb)) RETURNING key",
        value=json.dumps({"auto_analyze": True, "engine_steps_off": ["noise", "transcription"]}),
    )
    command.downgrade(alembic_config(database_url), BEFORE)
    assert old.all("SELECT id FROM analysis_runs") == [done]
    assert old.all("SELECT slot IS NULL AND is_current FROM analysis_runs") == [True]
    assert old.all("SELECT value FROM settings") == [
        {"auto_analyze": True, "engine_steps_off": ["noise"]}
    ]
    old.upgrade()
    assert old.all("SELECT id FROM analysis_runs") == [done]
