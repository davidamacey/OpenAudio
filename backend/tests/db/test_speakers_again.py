"""The speakers of a recording are looked for again: what a person typed, linked or moved stays with the one
it was about, and what has no place in the new result is kept and said by name."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict, NotFound
from app.db.enums import JobKind, JobStatus, Layer, ModelTask, RequestedVia, Source
from app.db.models import AnalysisRun, Annotation, Identity, Job, Recording, Speaker
from app.engine._gen import engine_pb2 as pb
from app.jobs import flow
from app.ml.runtime import Diarization, Turn
from app.repositories import analysis as repo
from app.schemas.speakers import SpeakerMerge, SpeakerUpdate
from app.services import identities, voiceprints
from app.services import speakers as service
from app.workers.handlers import analysis
from tests.db import factories
from tests.db.test_engine_speech import ALICE, BOB, SPEECH, ask, words
from tests.db.understand_job import diarize, meanwhile, run_it, runs, spoken
from tests.engine.analysis_samples import always
from tests.engine.fake_engine import FakeEngine
from tests.engine.speech_samples import raw, result_events, spoken_result, voice

pytestmark = pytest.mark.db

Make = Callable[[], Session]
Said = tuple[float, float, str]


@pytest.fixture
def db(committed: Make) -> Session:
    return committed()


@pytest.fixture
def speech(ai: FakeEngine) -> FakeEngine:
    ai.features += SPEECH
    ai.on("Submit", always(result_events(spoken_result())))
    return ai


def hears(engine: FakeEngine, *turns: Said) -> None:
    """The engine's answer from now on: these turns, and the voice `n` for the n-th speaker."""
    names = sorted({name for _, _, name in turns})
    result = spoken_result(
        diarize_records=[pb.DiarizeRecord(start_s=a, end_s=b, speaker=n) for a, b, n in turns],
        centroids=[pb.Centroid(label=n, vector=voice(i)) for i, n in enumerate(names)],
        overlap=None,
    )
    engine.on("Submit", always(result_events(result)))


def person(db: Session, name: str) -> Identity:
    row = Identity(name=f"{name} {uuid4()}", notes="a note", verified=True)
    db.add(row)
    db.flush()
    return row


def named(db: Session, rec: Recording) -> dict[str, Speaker]:
    """The two speakers of `spoken`: Alice by a typed name, Bob by a link, both with an old voice."""
    found = {s.local_label: s for s in service.repo.of_recording(db, rec.id)}
    alice, bob = found[ALICE], found[BOB]
    alice.display_name, alice.embedding = "Alice", voice(8)
    bob.identity_id, bob.embedding = person(db, "Bob").id, voice(9)
    db.flush()
    service.refresh_centroids(db, [bob.identity_id])
    db.commit()
    return found


def listed(db: Session, rec: Recording) -> list[Speaker]:
    db.expire_all()
    return service.repo.of_recording(db, rec.id)


def space(db: Session, speaker: Speaker) -> int | None:
    return db.get_one(AnalysisRun, speaker.run_id).model_version_id


def notices(row: Job) -> list[tuple[str, str]]:
    return [(n["code"], n["detail"]) for n in row.result["notices"]]


# --- the new speakers are not the old ones --------------------------------------------------------


def test_a_named_speaker_who_is_not_heard_any_more_is_kept_and_said(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    """Two people into one: Alice talks longer, so the one voice there is now is hers."""
    rec = spoken(db)
    before = named(db, rec)
    bob = db.get_one(Identity, before[BOB].identity_id)
    old_space = bob.voice_space_id
    turn = db.scalars(select(Annotation).where(Annotation.speaker_id == before[ALICE].id)).one()
    turn.end_s = 8.0
    db.commit()
    hears(speech, (0, 12, "SPEAKER_00"))
    row = ask(db, rec, ["diarization"])
    assert row.status == JobStatus.succeeded, row.error
    heard, kept = sorted(listed(db, rec), key=lambda s: -s.segment_count)
    assert (heard.display_name, heard.identity_id) == ("Alice", None)
    assert kept.identity_id == bob.id
    assert (kept.speech_s, kept.segment_count) == (0.0, 0), "no turn is his now"
    assert notices(row) == [("speaker_not_heard", bob.name)]
    assert bob.name in (row.summary or "")
    db.refresh(bob)
    assert (bob.notes, bob.voice_space_id) == ("a note", old_space)
    assert list(map(float, bob.centroid or [])) == voice(9)
    assert identities.get_identity(db, bob.public_id).appearance_count == 1


def test_a_hand_merge_that_is_split_again_says_where_the_name_went(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    found = named(db, rec)
    service.merge_speakers(
        db, SpeakerMerge(source_ids=[found[BOB].public_id], target_id=found[ALICE].public_id)
    )
    hears(speech, (0, 7, "SPEAKER_00"), (7, 12, "SPEAKER_01"))
    row = ask(db, rec, ["diarization"])
    assert [(s.local_label, s.display_name) for s in listed(db, rec)] == [
        (ALICE, "Alice"),
        (BOB, None),
    ]
    assert notices(row) == [("speaker_split", "Alice")]


def test_the_same_people_again_are_nothing_to_tell(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    bob = named(db, rec)[BOB].identity_id
    row = ask(db, rec, ["diarization"])
    assert [(s.local_label, s.display_name, s.identity_id) for s in listed(db, rec)] == [
        (ALICE, "Alice", None),
        (BOB, None, bob),
    ]
    assert notices(row) == []


def test_somebody_without_a_name_or_a_mark_is_not_kept(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    hears(speech, (20, 30, "SPEAKER_00"))
    row = ask(db, rec, ["diarization"])
    assert len(listed(db, rec)) == 1 and notices(row) == []


@pytest.fixture
def kept(db: Session, speech: FakeEngine, sent: list) -> tuple[Recording, Speaker, Speaker]:
    """A recording, Bob who is not heard any more, and somebody without a name who is."""
    rec = spoken(db)
    named(db, rec)[ALICE].display_name = None
    db.commit()
    hears(speech, (0, 6, "SPEAKER_00"))
    assert ask(db, rec, ["diarization"]).status == JobStatus.succeeded
    heard, bob = sorted(listed(db, rec), key=lambda s: -s.segment_count)
    assert bob.identity_id is not None and heard.identity_id is None
    return rec, bob, heard


def test_a_kept_speaker_is_given_to_the_one_who_speaks_now(
    db: Session, kept: tuple[Recording, Speaker, Speaker]
) -> None:
    rec, bob, heard = kept
    link, now = bob.identity_id, space(db, heard)
    service.merge_speakers(db, SpeakerMerge(source_ids=[bob.public_id], target_id=heard.public_id))
    [only] = listed(db, rec)
    assert (only.identity_id, only.segment_count, space(db, only)) == (link, 1, now)
    assert list(map(float, only.embedding or [])) == voice(0), "the older voice is not mixed in"
    who = db.get_one(Identity, link)
    assert who.voice_space_id == now and list(map(float, who.centroid or [])) == voice(0)


def test_a_kept_speaker_is_removed_when_asked(
    db: Session, kept: tuple[Recording, Speaker, Speaker]
) -> None:
    rec, bob, heard = kept
    link = bob.identity_id
    with pytest.raises(Conflict):
        service.delete_speaker(db, heard.public_id)
    service.delete_speaker(db, bob.public_id)
    assert [s.id for s in listed(db, rec)] == [heard.id]
    who = db.get_one(Identity, link)
    assert (who.notes, who.centroid) == ("a note", None)
    with pytest.raises(NotFound):
        service.delete_speaker(db, uuid4())


# --- marks a person made --------------------------------------------------------------------------


def by_hand(db: Session, rec: Recording, at: float, speaker: Speaker) -> None:
    turn = db.scalars(
        select(Annotation).where(
            Annotation.recording_id == rec.id,
            Annotation.layer == Layer.speaker,
            Annotation.start_s == at,
        )
    ).one()
    turn.speaker_id, turn.source = speaker.id, Source.model_edited
    db.commit()


def test_a_turn_moved_by_hand_keeps_its_words_when_speakers_are_found_again(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    """Bob's turn is Alice's, says the user: in the full analysis, and in the one of speakers alone."""
    rec = spoken(db)
    speech.on("Submit", always(result_events(spoken_result(segments=raw()))))
    assert ask(db, rec, ["diarization", "transcription"]).status == JobStatus.succeeded
    found = {s.local_label: s for s in listed(db, rec)}
    by_hand(db, rec, 6.0, found[ALICE])
    for steps in (["diarization", "transcription"], ["diarization"], ["transcription"]):
        assert ask(db, rec, steps).status == JobStatus.succeeded
        names = {s.id: s.local_label for s in listed(db, rec)}
        said = [(w, names[s]) for w, s in words(db, rec) if s is not None]
        assert said[2:] == [("Good", ALICE), ("day.", ALICE)], steps
        lines = db.scalars(
            select(Annotation.speaker_id)
            .where(Annotation.recording_id == rec.id, Annotation.layer == Layer.transcript)
            .order_by(Annotation.start_s)
        )
        assert [names[s] for s in lines if s is not None] == [ALICE, ALICE], steps


def test_the_speaker_the_engine_named_for_a_word_stays(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    """`there.` lies in Alice's turn and the engine heard Bob say it. The turns alone would say Alice."""
    rec = spoken(db)
    assert ask(db, rec, ["diarization", "transcription"]).status == JobStatus.succeeded
    assert ask(db, rec, ["diarization"]).status == JobStatus.succeeded
    names = {s.id: s.local_label for s in listed(db, rec)}
    assert [names[s] for _, s in words(db, rec) if s is not None] == [ALICE, BOB, BOB, BOB]


def test_words_go_to_somebody_who_is_new(db: Session, speech: FakeEngine, sent: list) -> None:
    """Bob was two people: what the second says is not Bob's only because the engine once said so."""
    rec = spoken(db)
    assert ask(db, rec, ["diarization", "transcription"]).status == JobStatus.succeeded
    hears(speech, (0, 6, "SPEAKER_00"), (6, 7, "SPEAKER_02"), (7, 12, "SPEAKER_01"))
    assert ask(db, rec, ["diarization"]).status == JobStatus.succeeded
    names = {s.id: s.local_label for s in listed(db, rec)}
    assert [names[s] for _, s in words(db, rec) if s is not None] == [
        ALICE,
        BOB,
        "SPEAKER_02",
        BOB,
    ]


def test_an_edited_mark_does_not_list_its_speaker_twice(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    by_hand(db, rec, 0.0, named(db, rec)[ALICE])
    assert ask(db, rec, ["diarization"]).status == JobStatus.succeeded
    assert [s.display_name for s in listed(db, rec)] == ["Alice", None]
    [edited] = db.scalars(
        select(Annotation).where(
            Annotation.recording_id == rec.id, Annotation.source == Source.model_edited
        )
    )
    [alice] = [s for s in listed(db, rec) if s.display_name]
    assert edited.speaker_id == alice.id
    assert alice.run_id == runs(db, rec, ModelTask.diarization)[-1].id


# --- merging speakers of two analyses -------------------------------------------------------------


def test_a_merge_keeps_the_voice_of_the_newest_analysis(
    db: Session, kept: tuple[Recording, Speaker, Speaker], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Into the older speaker too. Else the recording has no voiceprint of the model in use, nothing says
    so, and a newer model would not count it either."""
    rec, bob, heard = kept
    now = space(db, heard)
    merged = service.merge_speakers(
        db, SpeakerMerge(source_ids=[heard.public_id], target_id=bob.public_id)
    )
    assert merged.id == bob.public_id and merged.has_embedding
    [only] = listed(db, rec)
    assert space(db, only) == now and list(map(float, only.embedding or [])) == voice(0)
    monkeypatch.setattr(get_settings(), "engine_url", "http://engine:1")
    monkeypatch.setattr(get_settings(), "gpu_choice", "0")
    assert rec.id not in voiceprints.recordings_to_analyze(db)
    other = factories.recording(db)
    newer = factories.run(db, other, ModelTask.diarization)
    newer.engine_version = "10"
    repo.make_current(db, newer.id)
    db.commit()
    assert rec.id in voiceprints.recordings_to_analyze(db)


def test_a_recording_known_only_by_a_kept_voice_is_counted(
    db: Session, kept: tuple[Recording, Speaker, Speaker], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The speaker heard last said too little for a voiceprint, and a newer model may do better."""
    rec, _bob, heard = kept
    heard.embedding = None
    other = factories.recording(db)
    newer = factories.run(db, other, ModelTask.diarization)
    newer.engine_version = "10"
    repo.make_current(db, newer.id)
    db.commit()
    monkeypatch.setattr(get_settings(), "engine_url", "http://engine:1")
    monkeypatch.setattr(get_settings(), "gpu_choice", "0")
    assert rec.id in voiceprints.recordings_to_analyze(db)


# --- a rename while the speakers are written -------------------------------------------------------


def test_a_rename_during_the_write_is_not_lost(db: Session, sent: list, committed: Make) -> None:
    """The job has read the names and not stored its speakers yet."""
    rec = spoken(db)
    first = {s.local_label: s for s in service.repo.of_recording(db, rec.id)}[ALICE].public_id
    db.commit()
    writer = committed()
    diarize(writer, rec.id, Turn(0.0, 6.0, "NEW_A"), Turn(6.0, 12.0, "NEW_B"))

    def rename() -> None:
        service.update_speaker(committed(), first, SpeakerUpdate(display_name="Alice"))

    with meanwhile(db, rename):
        writer.commit()
    assert {s.local_label: s.display_name for s in listed(db, rec)} == {
        "NEW_A": "Alice",
        "NEW_B": None,
    }


def test_without_the_engine_the_same_is_said(
    db: Session, sent: list, media: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The speaker step of a server without the engine writes by the same path."""

    class OneVoice:
        sample_rate = 16000

        def diarize(self, *_: Any, **__: Any) -> Diarization:
            return Diarization([Turn(0.0, 5.0, "SPEAKER_00")], [], {"SPEAKER_00": voice(0)})

    rec = spoken(db)
    bob = db.get_one(Identity, named(db, rec)[BOB].identity_id)

    @contextmanager
    def model_run(ctx: Any, kind: ModelTask, *_: Any) -> Any:
        with ctx.session() as own:
            run_id = factories.run(own, own.get_one(Recording, rec.id), kind).id
        yield OneVoice(), run_id

    monkeypatch.setattr(analysis, "model_run", model_run)
    monkeypatch.setattr(analysis, "Diarizer", OneVoice)
    monkeypatch.setattr(analysis, "_audio", lambda *_: None)
    row = flow.create(db, JobKind.diarization, {}, via=RequestedVia.ui, recording_id=rec.id)
    db.commit()
    done = run_it(db, row)
    assert done.status == JobStatus.succeeded, done.error
    assert notices(done) == [("speaker_not_heard", bob.name)] and bob.name in (done.summary or "")
