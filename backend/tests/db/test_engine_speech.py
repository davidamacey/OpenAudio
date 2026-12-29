"""Speakers and transcript from the engine, in the job of the other steps: what is stored of them, and what
a person made that stays."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import grpc
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.enums import JobKind, JobStatus, Layer, ModelTask, RequestedVia, Source
from app.db.models import (
    Annotation,
    Identity,
    Job,
    ModelVersion,
    Recording,
    Speaker,
    TranscriptWord,
)
from app.engine._gen import engine_pb2 as pb
from app.jobs import flow
from app.repositories import analysis as repo
from app.schemas.recordings import AnalyzeOptions
from app.services import speakers as speakers_service
from tests.db import factories
from tests.db.understand_job import DOG, job, labels, run_it, runs, spoken, submitted
from tests.engine.analysis_samples import always, report, scores
from tests.engine.fake_engine import FakeEngine, off, refuse
from tests.engine.speech_samples import provenance, raw, result_events, spoken_result, voice

pytestmark = pytest.mark.db

SPEECH = ["jobs.asr", "jobs.diarize", "jobs.assembly", "jobs.assembly.assigned"]
ALICE, BOB = "SPEAKER_00", "SPEAKER_01"


@pytest.fixture
def db(committed: Callable[[], Session]) -> Session:
    return committed()


@pytest.fixture
def speech(ai: FakeEngine) -> FakeEngine:
    ai.features += [*SPEECH, "jobs.analysis.language"]
    ai.on("Submit", always(result_events(spoken_result())))
    return ai


def plain(db: Session) -> Recording:
    rec = factories.recording(db, original_key="recordings/x/original.mp3")
    db.commit()
    return rec


def ask(db: Session, rec: Recording, steps: list[str], **options: Any) -> Job:
    row = flow.create(
        db,
        JobKind.understand,
        {"steps": steps, "options": AnalyzeOptions(**options).model_dump()},
        via=RequestedVia.ui,
        recording_id=rec.id,
    )
    db.commit()
    return run_it(db, row)


def people(db: Session, rec: Recording) -> dict[int, str]:
    found = db.scalars(select(Speaker).where(Speaker.recording_id == rec.id))
    return {s.id: s.local_label for s in found}


def words(db: Session, rec: Recording) -> list[tuple[str, int | None]]:
    rows = db.execute(
        select(TranscriptWord.word, TranscriptWord.speaker_id)
        .join(Annotation, Annotation.id == TranscriptWord.annotation_id)
        .where(Annotation.recording_id == rec.id)
        .order_by(TranscriptWord.start_s)
    )
    return [(w, s) for w, s in rows]


def test_speakers_transcript_and_sounds_come_from_one_job(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = plain(db)
    mood = pb.TurnVoice(id="t", start_s=6, end_s=12, affect=scores(happy=0.7))
    found = pb.Analysis(slots=[report("events"), report("affect")], events=[DOG], turns=[mood])
    speech.on("Submit", always(result_events(spoken_result(analysis=found))))
    row = ask(db, rec, ["emotion", "events", "transcription", "diarization"])
    assert row.status == JobStatus.succeeded, row.error
    assert len(submitted(speech)) == 1
    names = people(db, rec)
    assert sorted(names.values()) == [ALICE, BOB]
    [emotion] = db.scalars(
        select(Annotation).where(
            Annotation.recording_id == rec.id, Annotation.layer == Layer.emotion
        )
    )
    assert emotion.speaker_id is not None and names[emotion.speaker_id] == BOB, "this job's own"
    assert labels(db, rec, Layer.transcript) == ["Hello there.", "Good day."]
    assert labels(db, rec, Layer.overlap) == ["overlap"] and labels(db, rec, Layer.event) == ["Dog"]
    for kind, key, licence in (
        (ModelTask.diarization, "avencera/speakrs-models", "CC-BY-4.0"),
        (ModelTask.transcription, "parakeet-tdt-0_6b-v3", "CC-BY-4.0"),
    ):
        [run] = runs(db, rec, kind)
        assert (run.is_current, run.slot, run.slot_state) == (True, kind.value, "done")
        assert run.engine_version == "9.9.9"
        version = db.get_one(ModelVersion, run.model_version_id)
        assert (version.model_key, version.licence) == (key, licence)
    assert row.result["steps"]["transcription"]["rows"] == 2
    assert row.result["notices"] == []


def test_word_speakers_come_from_the_engine(db: Session, speech: FakeEngine, sent: list) -> None:
    """`there.` lies in Alice's turn and the engine heard Bob say it."""
    rec = plain(db)
    assert ask(db, rec, ["diarization", "transcription"]).status == JobStatus.succeeded
    names = people(db, rec)
    assert [(w, names[s]) for w, s in words(db, rec) if s is not None] == [
        ("Hello", ALICE),
        ("there.", BOB),
        ("Good", BOB),
        ("day.", BOB),
    ]


def test_a_turn_made_by_hand_says_who_spoke(db: Session, speech: FakeEngine, sent: list) -> None:
    """Of the words in its middle, and of no other word."""
    rec = spoken(db)
    carol = factories.speaker(db, rec, runs(db, rec, ModelTask.diarization)[0], "SPEAKER_09", None)
    factories.annotation(
        db, rec, 6.4, 7.05, layer=Layer.speaker, source=Source.human, speaker_id=carol.id
    )
    db.commit()
    assert ask(db, rec, ["diarization", "transcription"]).status == JobStatus.succeeded
    names = people(db, rec)
    assert [names[s] for _, s in words(db, rec) if s is not None] == [
        ALICE,
        BOB,
        "SPEAKER_09",
        BOB,
    ]


def test_a_transcript_alone_reads_the_stored_turns(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    alone = spoken_result(
        diarize_records=[], centroids=[], overlap=None, assigned_segments=[], segments=raw()
    )
    speech.on("Submit", always(result_events(alone)))
    assert ask(db, rec, ["transcription"]).status == JobStatus.succeeded
    names = people(db, rec)
    assert [names[s] for _, s in words(db, rec) if s is not None] == [ALICE, ALICE, BOB, BOB]


def test_a_speaker_without_a_voiceprint_is_stored(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = plain(db)
    assert ask(db, rec, ["diarization"]).status == JobStatus.succeeded
    found = {
        s.local_label: s for s in db.scalars(select(Speaker).where(Speaker.recording_id == rec.id))
    }
    assert found[ALICE].embedding is not None and found[BOB].embedding is None
    assert found[BOB].speech_s == 6.0
    wired = {
        s.local_label: s.has_embedding for s in speakers_service.to_wire(db, list(found.values()))
    }
    assert wired == {ALICE: True, BOB: False}


def test_hand_edits_survive_a_new_transcript(db: Session, speech: FakeEngine, sent: list) -> None:
    rec = plain(db)
    assert ask(db, rec, ["diarization", "transcription"]).status == JobStatus.succeeded
    line = db.scalars(select(Annotation).where(Annotation.label == "Hello there.")).one()
    line.label, line.source = "Hello, dear.", Source.model_edited
    db.commit()
    kept = line.id
    assert ask(db, rec, ["diarization", "transcription"]).status == JobStatus.succeeded
    stored = db.get(Annotation, kept)
    assert stored is not None and stored.label == "Hello, dear."
    assert labels(db, rec, Layer.transcript).count("Good day.") == 1, (
        "the machine's own is replaced"
    )


def test_names_and_links_survive_the_new_space(db: Session, speech: FakeEngine, sent: list) -> None:
    """The voices of the older model go. Who they are, the name somebody typed and the notes stay."""
    rec = spoken(db)
    old = {
        s.local_label: s for s in db.scalars(select(Speaker).where(Speaker.recording_id == rec.id))
    }
    alice = Identity(name=f"Alice {rec.public_id}", notes="the chair", verified=True)
    db.add(alice)
    db.flush()
    # The labels of two passes mean nothing: who speaks first was SPEAKER_01 before.
    old[ALICE].local_label = "SPEAKER_07"
    old[ALICE].identity_id, old[ALICE].embedding = alice.id, voice(9)
    old[BOB].display_name = "Bob from sales"
    speakers_service.refresh_centroids(db, [alice.id])
    before, was = alice.voice_space_id, {s.id for s in old.values()}
    db.commit()
    assert ask(db, rec, ["diarization"]).status == JobStatus.succeeded
    now = {
        s.local_label: s for s in db.scalars(select(Speaker).where(Speaker.recording_id == rec.id))
    }
    assert was == {s.id for s in now.values()}, "the same two people"
    assert old[ALICE].id == now[ALICE].id, "by when they talk and not by label"
    assert now[ALICE].identity_id == alice.id and now[ALICE].display_name is None
    assert now[BOB].display_name == "Bob from sales" and now[BOB].identity_id is None
    db.refresh(alice)
    assert (alice.name, alice.notes, alice.verified) == (
        f"Alice {rec.public_id}",
        "the chair",
        True,
    )
    assert alice.voice_space_id != before and alice.centroid is not None
    assert list(map(float, alice.centroid)) == voice(0), "nothing of the older voiceprint is left"


def test_a_name_does_not_go_to_somebody_who_speaks_at_other_times(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    for s in db.scalars(select(Speaker).where(Speaker.recording_id == rec.id)):
        s.display_name = f"was {s.local_label}"
    db.commit()
    elsewhere = [pb.DiarizeRecord(start_s=20, end_s=30, speaker=ALICE)]
    speech.on("Submit", always(result_events(spoken_result(diarize_records=elsewhere))))
    assert ask(db, rec, ["diarization"]).status == JobStatus.succeeded
    names = {
        s.display_name: s.segment_count
        for s in db.scalars(select(Speaker).where(Speaker.recording_id == rec.id))
    }
    assert names == {None: 1, f"was {ALICE}": 0, f"was {BOB}": 0}


# --- what the job says ----------------------------------------------------------------------------


def codes(row: Job) -> list[str]:
    return [n["code"] for n in row.result["notices"]]


def test_a_speaker_count_is_not_dropped_in_silence(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = plain(db)
    for option in ("num_speakers", "min_speakers", "max_speakers"):
        row = ask(db, rec, ["diarization"], **{option: 2})
        assert codes(row) == ["speaker_count_not_used"], option
        assert "the number of speakers given was not used" in (row.summary or "")
    assert codes(ask(db, rec, ["transcription"], num_speakers=2)) == []


def test_an_engine_with_parakeet_alone_says_so(db: Session, speech: FakeEngine, sent: list) -> None:
    rec = plain(db)
    alone = provenance(
        asr_routing_reason="only_family_installed", asr_warnings=["language_not_checked"]
    )
    slots = pb.Analysis(slots=[report("language", "SKIPPED", "not_installed")])
    speech.on(
        "Submit",
        always(result_events(spoken_result(language="", provenance=alone, analysis=slots))),
    )
    row = ask(db, rec, ["diarization", "transcription", "language"])
    assert row.status == JobStatus.succeeded
    assert codes(row) == ["only_family_installed", "language_not_checked"]
    assert "No language result: its model is not installed on the engine." in (row.summary or "")
    [run] = runs(db, rec, ModelTask.transcription)
    assert run.params["routing_reason"] == "only_family_installed"
    assert run.params["warnings"] == ["language_not_checked"] and run.params["language"] is None


def test_a_recording_in_two_languages_says_that_its_transcript_has_one(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = plain(db)
    windows = [
        pb.LanguageWindow(start_s=0, end_s=6, languages=scores(en=0.95)),
        pb.LanguageWindow(start_s=6, end_s=12, languages=scores(ja=0.95)),
    ]
    heard = pb.Analysis(slots=[report("language")], languages=windows)
    speech.on("Submit", always(result_events(spoken_result(analysis=heard))))
    row = ask(db, rec, ["diarization", "transcription", "language"])
    assert labels(db, rec, Layer.language) == ["en", "ja"], "over the engine's own turns"
    assert row.result["notices"] == [{"code": "one_language_per_file", "detail": "en, ja"}]


def test_the_languages_a_transcripts_own_model_does_not_tell(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    """The engine offers the step, and calls it not offered in a job whose transcript Parakeet wrote."""
    slot = pb.AnalysisSlotReport(
        slot="language", state=pb.ANALYSIS_SLOT_STATE_SKIPPED, reason="not_offered"
    )
    skipped = spoken_result(analysis=pb.Analysis(slots=[slot]))
    speech.on("Submit", always(result_events(skipped)))
    row = ask(db, plain(db), ["diarization", "transcription", "language"])
    assert row.result["steps"]["language"]["reason"] == "transcript_without_language"
    assert "run this step alone" in (row.summary or "")
    row = ask(db, plain(db), ["diarization", "language"])
    assert row.result["steps"]["language"]["reason"] == "not_offered"


def test_a_model_the_engine_lacks_is_refused_and_nothing_replaces_it(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = plain(db)

    def missing(_request: Any, context: grpc.ServicerContext) -> Any:
        refuse(context, grpc.StatusCode.FAILED_PRECONDITION, "MODEL_NOT_SERVED")

    speech.on("Submit", missing)
    row = ask(db, rec, ["transcription"])
    assert row.status == JobStatus.failed and row.error
    assert len(submitted(speech)) == 1 and runs(db, rec, ModelTask.transcription) == []


def test_speech_that_is_off_is_said_and_the_rest_runs(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    speech.features = ["jobs.analysis.events"]
    speech.capabilities = [off("speakers", "not_installed", "diar"), off("transcription", "paused")]
    found = pb.Analysis(slots=[report("events")], events=[DOG])
    speech.on("Submit", always(result_events(pb.JobResult(analysis=found))))
    row = ask(db, rec, ["diarization", "transcription", "events"])
    assert row.status == JobStatus.succeeded, row.error
    assert sorted(people(db, rec).values()) == [ALICE, BOB], "the stored ones stay"
    [run] = runs(db, rec, ModelTask.transcription)
    assert (run.slot_state, run.slot_reason, run.is_current) == ("skipped", "paused", False)
    assert runs(db, rec, ModelTask.diarization)[-1].slot_reason == "not_installed"


def test_moods_need_speech_that_somebody_looked_for(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    """The speakers are off and nothing is stored: the engine would refuse the whole job."""
    rec = plain(db)
    speech.features = ["jobs.analysis.affect", "jobs.analysis.events"]
    found = pb.Analysis(slots=[report("events")], events=[DOG])
    speech.on("Submit", always(result_events(pb.JobResult(analysis=found))))
    row = ask(db, rec, ["diarization", "emotion", "events"])
    assert row.status == JobStatus.succeeded, row.error
    assert not submitted(speech)[0].analysis.affect
    assert runs(db, rec, ModelTask.emotion)[0].slot_reason == "no_turns"


def test_malformed_speakers_cost_the_transcript_nothing(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    broken = spoken_result(centroids=[pb.Centroid(label=ALICE, vector=[1.0] * 3)])
    speech.on("Submit", always(result_events(broken)))
    row = ask(db, rec, ["diarization", "transcription"])
    assert row.status == JobStatus.succeeded
    assert runs(db, rec, ModelTask.diarization)[-1].slot_reason == "malformed_result"
    names = people(db, rec)
    assert [names[s] for _, s in words(db, rec) if s is not None] == [ALICE, ALICE, BOB, BOB]


def test_a_newer_pass_without_a_transcript_moves_the_old_words(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = plain(db)
    ask(db, rec, ["diarization", "transcription"])
    assert ask(db, rec, ["diarization"]).status == JobStatus.succeeded
    names = people(db, rec)
    assert len(names) == 2 and {names[s] for _, s in words(db, rec) if s is not None} == {
        ALICE,
        BOB,
    }


def test_the_runs_of_a_recording_are_current_once(
    db: Session, speech: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    for _ in range(2):
        run_it(db, job(db, rec, ["diarization", "transcription"]))
    for kind in (ModelTask.diarization, ModelTask.transcription):
        current = repo.current_run(db, rec.id, kind)
        assert current is not None and current.id == runs(db, rec, kind)[-1].id
