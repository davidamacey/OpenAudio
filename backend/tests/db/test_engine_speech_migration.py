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


Voices = list[tuple[int, int | None]]


def _person(old: Old, name: str, voices: Voices, known_by: int = 7) -> int:
    """`voices`: a run and the direction of the voiceprint it made, None for a speaker without one.
    `known_by`: the centroid there is, whatever the speakers say."""
    who = old.one(
        "INSERT INTO identities (name, notes, centroid) "
        "VALUES (:name, 'a note', CAST(:v AS vector)) RETURNING id",
        name=name,
        v=json.dumps(factories.unit(known_by)),
    )
    _speakers(old, who, name, voices)
    return who


def _speakers(old: Old, who: int, name: str, voices: Voices) -> None:
    for n, (run, voice) in enumerate(voices):
        old.one(
            "INSERT INTO speakers (recording_id, run_id, local_label, identity_id, embedding) "
            "SELECT recording_id, id, :label, :who, CAST(:v AS vector) FROM analysis_runs "
            "WHERE id = :run RETURNING id",
            label=f"{name} {n}",
            who=who,
            v=None if voice is None else json.dumps(factories.unit(voice)),
            run=run,
        )


def _known(old: Old) -> dict[str, tuple[int | None, list[float] | None]]:
    """Name -> the model and the centroid."""
    rows = old.all(
        "SELECT jsonb_build_array(name, voice_space_id, centroid::text) FROM identities ORDER BY id"
    )
    return {n: (space, None if c is None else json.loads(c)) for n, space, c in rows}


def _model(old: Old, run: int) -> int:
    return old.one("SELECT model_version_id FROM analysis_runs WHERE id = :run", run=run)


def _between(*directions: int) -> list[float]:
    mean = [0.0] * 256
    for d in directions:
        mean[d] = len(directions) ** -0.5
    return mean


def test_a_centroid_is_made_again_from_the_newest_model(old: Old) -> None:
    first, second = (old.run(old.recording(), "diarization") for _ in range(2))
    _person(old, "one", [(first, 0), (first, 1)])
    _person(old, "mixed", [(second, 2), (first, 0), (second, 3)])
    # Its centroid is of both models; the speaker of the second one was deleted with his recording.
    _person(old, "looks pure", [(first, 4)], known_by=5)
    _person(old, "nobody left", [])
    _person(old, "no voiceprint", [(second, None)])
    old.upgrade()
    known = _known(old)
    for name, run, mean in (
        ("one", first, _between(0, 1)),
        ("mixed", second, _between(2, 3)),
        ("looks pure", first, _between(4)),
    ):
        space, centroid = known.pop(name)
        assert space == _model(old, run), name
        assert centroid == pytest.approx(mean), name
    assert known == {"nobody left": (None, None), "no voiceprint": (None, None)}
    assert old.all("SELECT DISTINCT notes FROM identities") == ["a note"]
    assert old.all("SELECT count(*) FROM speakers WHERE identity_id IS NOT NULL") == [7]


def _by_engine(old: Old) -> int:
    run = old.run(old.recording(), "diarization")
    old.one(
        "UPDATE analysis_runs SET slot = 'diarization', slot_state = 'done', engine_version = '1' "
        "WHERE id = :run RETURNING id",
        run=run,
    )
    return run


def test_down_leaves_no_voiceprint_an_older_application_would_compare_with_its_own(
    old: Old, database_url: str
) -> None:
    before = old.run(old.recording(), "diarization")
    old.upgrade(HERE)
    engine = _by_engine(old)
    for name, voices in (
        ("both", [(before, 0), (engine, 1)]),
        ("new", [(engine, 1)]),
        ("old", [(before, 0)]),
    ):
        run, voice = voices[-1]
        who = old.one(
            "INSERT INTO identities (name, centroid, voice_space_id) "
            "VALUES (:name, CAST(:v AS vector), :space) RETURNING id",
            name=name,
            v=json.dumps(factories.unit(voice)),
            space=_model(old, run),
        )
        _speakers(old, who, name, list(voices))
    command.downgrade(alembic_config(database_url), BEFORE)
    left = old.all(
        "SELECT DISTINCT run_id FROM speakers WHERE embedding IS NOT NULL ORDER BY run_id"
    )
    assert left == [before]
    rows = old.all("SELECT jsonb_build_array(name, centroid::text) FROM identities ORDER BY id")
    known = {n: None if c is None else json.loads(c) for n, c in rows}
    assert known.pop("new") is None
    assert known == {"both": pytest.approx(_between(0)), "old": pytest.approx(_between(0))}
    assert old.all("SELECT count(*) FROM speakers WHERE identity_id IS NOT NULL") == [4]
    old.upgrade()
    assert {n: s for n, (s, _) in _known(old).items()} == {
        "both": _model(old, before),
        "new": None,
        "old": _model(old, before),
    }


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
        value=json.dumps(
            {"auto_analyze": True, "engine_steps_off": ["noise", "voice", "transcription"]}
        ),
    )
    figures = {"f0_median_hz": 110.5, "jitter_pct": None}
    for label, stats in (
        ("engine", {**figures, "source": "engine", "rules_version": "delivery-1"}),
        ("praat", figures),
        ("nobody", None),
    ):
        old.one(
            "INSERT INTO speakers (recording_id, run_id, local_label, voice_stats) "
            "VALUES (:rec, :run, :label, CAST(:stats AS jsonb)) RETURNING id",
            rec=rec,
            run=done,
            label=label,
            stats=None if stats is None else json.dumps(stats),
        )
    command.downgrade(alembic_config(database_url), BEFORE)
    assert old.all("SELECT voice_stats FROM speakers ORDER BY id") == [figures, figures, None]
    assert old.all("SELECT id FROM analysis_runs") == [done]
    assert old.all("SELECT slot IS NULL AND is_current FROM analysis_runs") == [True]
    assert old.all("SELECT value FROM settings") == [
        {"auto_analyze": True, "engine_steps_off": ["noise"]}
    ]
    old.upgrade()
    assert old.all("SELECT id FROM analysis_runs") == [done]
