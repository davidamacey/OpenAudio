"""What 0009 does to the ratings there are, and what its way back leaves an older application."""

from __future__ import annotations

import json
from collections.abc import Iterator

import pytest
from alembic import command

from tests.db.conftest import alembic_config
from tests.db.old_database import Old, database_at

pytestmark = pytest.mark.db

BEFORE, HERE = "0008_recording_loudness", "0009_sound_quality"
SCORES = (
    "SELECT jsonb_build_array(speech_mos, aes_pq, scorer, run_id IS NOT NULL) FROM quality_scores"
)


@pytest.fixture
def old(database_url: str) -> Iterator[Old]:
    with database_at(database_url, BEFORE) as database:
        yield database


def test_ratings_stay_both_ways(old: Old, database_url: str) -> None:
    """The ones of before with their speech score, and the engine's without its run and its name."""
    first, second = old.recording(), old.recording()
    spoken = old.run(first, "quality")
    old.one(
        "INSERT INTO quality_scores (recording_id, run_id, speech_mos, aes_pq, scorer) "
        "VALUES (:rec, :run, 3.5, 6.5, 'mos+aes') RETURNING recording_id",
        rec=first,
        run=spoken,
    )
    old.upgrade(HERE)
    assert old.all(SCORES) == [[3.5, 6.5, "mos+aes", True]]
    old.run(second, "sound_quality")
    old.one(
        "INSERT INTO quality_scores (recording_id, aes_pq) VALUES (:rec, 7.5) RETURNING recording_id",
        rec=second,
    )
    kept_off = {"steps": ["vad", "sound_quality"], "engine_steps_off": ["noise", "sound_quality"]}
    old.one(
        "INSERT INTO settings (key, value) VALUES ('analysis', CAST(:value AS jsonb)) RETURNING key",
        value=json.dumps(kept_off),
    )
    command.downgrade(alembic_config(database_url), BEFORE)
    assert old.all(f"{SCORES} ORDER BY recording_id") == [
        [3.5, 6.5, "mos+aes", True],
        [None, 7.5, "audiobox-aesthetics", False],
    ]
    assert old.all("SELECT id FROM analysis_runs") == [spoken]
    assert old.all("SELECT task::text FROM model_versions") == ["quality"]
    assert old.all("SELECT value FROM settings") == [
        {"steps": ["vad"], "engine_steps_off": ["noise"]}
    ]
    old.upgrade()
    assert old.all("SELECT count(*) FROM quality_scores") == [2]
