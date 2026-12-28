"""The voice measures of the engine as the figures of each speaker: whose a turn is, what replaces what, and
the comparison with Praat over what is stored."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.voice import Measurement, VoiceTrack
from app.cli import compare_voice
from app.db.enums import JobStatus, Layer, ModelTask, Source
from app.db.models import ModelVersion, Recording, Speaker
from app.engine._gen import engine_pb2 as pb
from app.ml.runtime import Span, Turn
from app.repositories import analysis as repo
from app.services import speakers as speakers_service
from app.storage.local import LocalStorage
from app.workers.handlers.understand_write import _write_voices
from tests.db import factories
from tests.db.understand_job import diarize, job, run_it, runs, spoken, submitted
from tests.engine.analysis_samples import always, answer, report
from tests.engine.fake_engine import FakeEngine
from tests.engine.speech_samples import result_events, spoken_result

pytestmark = pytest.mark.db

PRAAT = {"f0_median_hz": 99.0, "voiced_fraction": 0.5, "measured_s": 60.0}
RULES = pb.AnalysisModel(
    id="ot-prosody", revision="9.9.9", licence="Apache-2.0", rules_version="delivery-1"
)


@pytest.fixture
def db(committed: Callable[[], Session]) -> Session:
    return committed()


@pytest.fixture
def prosody(ai: FakeEngine) -> FakeEngine:
    ai.features += ["jobs.analysis.delivery", "jobs.diarize"]
    return ai


def voice(start_s: float, end_s: float, pitch_hz: float, share: float = 0.5) -> pb.TurnVoice:
    return pb.TurnVoice(
        id="t",
        start_s=start_s,
        end_s=end_s,
        delivery=pb.Delivery(pitch_hz=pitch_hz),
        voice=pb.VoiceReport(voiced_share=share, hnr_db=12),
    )


def heard(*turns: pb.TurnVoice, state: str = "DONE", reason: str = "") -> pb.Analysis:
    return pb.Analysis(slots=[report("delivery", state, reason, model=RULES)], turns=turns)


BOTH = (voice(0, 6, 110), voice(6, 12, 220))


def people(db: Session, rec: Recording) -> list[Speaker]:
    db.expire_all()
    found = select(Speaker).where(Speaker.recording_id == rec.id).order_by(Speaker.local_label)
    return list(db.scalars(found))


def pitches(db: Session, rec: Recording) -> list[float | None]:
    return [(s.voice_stats or {}).get("f0_median_hz") for s in people(db, rec)]


def measured_by_praat(db: Session, rec: Recording) -> None:
    """A run and its figures as this app made them itself."""
    run = factories.run(db, rec, ModelTask.voice)
    repo.make_current(db, run.id)
    for speaker in people(db, rec):
        speaker.voice_stats = PRAAT
    db.commit()


def test_every_speaker_gets_the_figures_of_his_turns(
    db: Session, prosody: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    measured_by_praat(db, rec)
    assert [s.voice_stats.source for s in _wire(db, rec)] == ["praat", "praat"]
    prosody.on("Submit", always(answer(heard(*BOTH))))
    row = run_it(db, job(db, rec, ["voice"]))
    assert row.status == JobStatus.succeeded, row.error
    [request] = submitted(prosody)
    assert request.analysis.voice_report and len(request.analysis.windows) == 2
    assert pitches(db, rec) == [110.0, 220.0]
    stats = people(db, rec)[0].voice_stats
    assert stats is not None
    assert (stats["source"], stats["rules_version"]) == ("engine", "delivery-1")
    assert (stats["measured_s"], stats["voiced_fraction"]) == (6.0, 0.5)
    assert stats["jitter_pct"] is None, "not measured, so not 0"
    old, new = runs(db, rec, ModelTask.voice)
    assert (old.is_current, new.is_current, new.slot) == (False, True, "delivery")
    model = db.get_one(ModelVersion, new.model_version_id)
    assert (model.model_key, model.licence) == ("ot-prosody", "Apache-2.0")
    assert "Measured the voice in 2 turns" in (row.summary or "")
    [first, _] = _wire(db, rec)
    assert (first.voice_stats.source, first.voice_stats.f0_median_hz) == ("engine", 110.0)


def _wire(db: Session, rec: Recording) -> list[Any]:
    return speakers_service.to_wire(db, people(db, rec))


def test_the_speakers_of_the_same_job_are_the_ones_measured(
    db: Session, prosody: FakeEngine, sent: list
) -> None:
    rec = factories.recording(db, original_key="recordings/x/original.mp3")
    db.commit()
    prosody.on("Submit", always(result_events(spoken_result(analysis=heard(*BOTH)))))
    row = run_it(db, job(db, rec, ["voice", "diarization"]))
    assert row.status == JobStatus.succeeded, row.error
    assert not submitted(prosody)[0].analysis.windows, "the engine's own turns"
    assert pitches(db, rec) == [110.0, 220.0]


@pytest.mark.parametrize(
    ("state", "reason"), [("SKIPPED", "paused"), ("FAILED", "internal"), ("PARTIAL", "deadline")]
)
def test_what_is_not_whole_leaves_the_figures_there_are(
    db: Session, prosody: FakeEngine, sent: list, state: str, reason: str
) -> None:
    rec = spoken(db)
    measured_by_praat(db, rec)
    prosody.on("Submit", always(answer(heard(BOTH[0], state=state, reason=reason))))
    run_it(db, job(db, rec, ["voice"]))
    assert [s.voice_stats for s in people(db, rec)] == [PRAAT, PRAAT]


def test_a_part_is_better_than_nothing_for_new_speakers(
    db: Session, prosody: FakeEngine, sent: list
) -> None:
    """The run of before is whole and still the current one, but its figures went with its speakers."""
    rec = spoken(db)
    measured_by_praat(db, rec)
    diarize(db, rec.id, Turn(0, 6, "SPEAKER_00"), Turn(6, 12, "SPEAKER_01"))
    db.commit()
    assert pitches(db, rec) == [None, None]
    prosody.on("Submit", always(answer(heard(BOTH[0], state="PARTIAL", reason="deadline"))))
    row = run_it(db, job(db, rec, ["voice"]))
    assert row.status == JobStatus.succeeded and "Not complete" in (row.summary or "")
    assert pitches(db, rec) == [110.0, None]


def test_a_speaker_who_was_not_measured_loses_the_figures_of_before(
    db: Session, prosody: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    measured_by_praat(db, rec)
    prosody.on("Submit", always(answer(heard(BOTH[1]))))
    run_it(db, job(db, rec, ["voice"]))
    assert pitches(db, rec) == [None, 220.0]


def test_without_speakers_the_job_says_what_is_missing(
    db: Session, prosody: FakeEngine, sent: list
) -> None:
    rec = factories.recording(db, original_key="recordings/x/original.mp3")
    run = factories.run(db, rec, ModelTask.vad)
    repo.make_current(db, run.id)
    factories.annotation(db, rec, 0, 12, layer=Layer.speech, source=Source.model, run_id=run.id)
    db.commit()
    prosody.on("Submit", always(answer(heard(voice(0, 12, 110)))))
    row = run_it(db, job(db, rec, ["voice"]))
    assert row.status == JobStatus.succeeded
    assert [n["code"] for n in row.result["notices"]] == ["voices_without_speakers"]
    assert "run speaker detection" in (row.summary or "")


def test_the_figures_of_many_speakers_take_no_more_statements(
    engine: Any, queries_of: Callable[[int], int]
) -> None:
    assert queries_of(2) == queries_of(12)


@pytest.fixture
def queries_of(
    db: Session, counted: Callable[[Session], AbstractContextManager[list[str]]]
) -> Callable[[int], int]:
    def count(speakers: int) -> int:
        rec = factories.recording(db)
        run = factories.run(db, rec, ModelTask.diarization)
        repo.make_current(db, run.id)
        voices = []
        for i in range(speakers):
            who = factories.speaker(db, rec, run, f"S{i:02}", None)
            factories.annotation(
                db,
                rec,
                i,
                i + 1,
                layer=Layer.speaker,
                source=Source.model,
                run_id=run.id,
                speaker_id=who.id,
            )
            track = VoiceTrack([100.0 + i], [None], [None], [None])
            voices.append((Span(i, i + 1), Measurement(track, 1.0, 1.0, 1.0)))
        db.commit()
        with counted(db) as seen:
            assert _write_voices(db, rec.id, voices, "r")
        assert pitches(db, rec) == [100.0 + i for i in range(speakers)]
        return len(seen)

    return count


def test_the_comparison_measures_the_stored_turns_with_praat(
    db: Session,
    prosody: FakeEngine,
    media: Path,
    sent: list,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Two tones, and an engine that hears them right, then one of them a semitone too high."""
    sr = 16000
    t = np.arange(sr * 6) / sr
    tones = [
        sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 8)) * 0.1 for f in (110.0, 220.0)
    ]
    rec = spoken(db, canonical_key="recordings/x/canonical.flac")
    path = LocalStorage(media).local_path("recordings/x/canonical.flac")
    path.parent.mkdir(parents=True)
    sf.write(path, np.concatenate(tones), sr)
    monkeypatch.setattr(compare_voice, "get_storage", lambda: LocalStorage(media))
    listed = tmp_path / "ids"
    listed.write_text(str(rec.public_id))
    arguments = ["--recordings", str(listed), "--at-least", "1"]

    def pitch_line() -> str:
        [line] = [x for x in capsys.readouterr().out.splitlines() if x.startswith("f0_median_hz")]
        return line

    measured_by_praat(db, rec)
    assert compare_voice.main(arguments) == 2, "nothing of the engine's to compare"
    assert "no speaker has measures of the engine" in capsys.readouterr().err
    prosody.on("Submit", always(answer(heard(*BOTH))))
    run_it(db, job(db, rec, ["voice"]))
    assert compare_voice.main(arguments) == 1, "no formant was compared"
    assert pitch_line().endswith("ok")
    prosody.on("Submit", always(answer(heard(BOTH[0], voice(6, 12, 233)))))
    run_it(db, job(db, rec, ["voice"]))
    assert compare_voice.main(arguments) == 1
    assert pitch_line().endswith("MISSED")
