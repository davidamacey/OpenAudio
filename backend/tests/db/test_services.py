"""Services against the real schema: upload dedupe and delete, labels editing, speakers merge and
match, identities, collections (plan 6: Ingest, Labels, Speaker match, URL import / delete)."""

from __future__ import annotations

import io
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict, Invalid
from app.db.enums import Layer, ModelTask, RequestedVia, Source
from app.db.models import (
    Annotation,
    Identity,
    ModelVersion,
    Recording,
    Speaker,
    TranscriptWord,
)
from app.ml.runtime import Diarization, Turn
from app.repositories import analysis as analysis_repo
from app.schemas.annotations import AnnotationCreate, AnnotationUpdate, BulkRequest, BulkSet
from app.schemas.collections import CollectionCreate
from app.schemas.recordings import IngestAccepted
from app.schemas.speakers import IdentityCreate, SpeakerMerge
from app.services import collections, identities, ingest, labels, recordings, speakers
from app.storage.local import LocalStorage
from app.workers.handlers.speech_write import write_diarization
from tests.db import factories

pytestmark = pytest.mark.db


@pytest.fixture
def store(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path / "media")


def _upload(
    db: Session, store: LocalStorage, data: bytes, collection: UUID | None = None
) -> IngestAccepted:
    settings = get_settings().model_copy(update={"scratch_dir": store.root.parent / "scratch"})
    return ingest.accept_upload(
        db,
        store,
        settings,
        io.BytesIO(data),
        "../../etc/My File.WAV",
        collection_id=collection,
        analyze=False,
        via=RequestedVia.ui,
    )


def test_upload_stores_the_original_under_its_id_and_dedupes_into_the_collection(
    db: Session, store: LocalStorage, sent: list
) -> None:
    first = _upload(db, store, b"RIFF-audio-bytes")
    rec = first.recording
    assert rec is not None
    assert rec.name == "My File" and [k for k, *_ in sent] == ["openaudio.ingest"]
    stored = list((store.root / "recordings" / str(rec.id)).iterdir())
    assert [p.name for p in stored] == ["original.wav"]
    coll = collections.create_collection(db, CollectionCreate(name="Case 7"))
    again = _upload(db, store, b"RIFF-audio-bytes", coll.id)
    assert again.recording is not None and again.recording.id == rec.id
    assert again.recording.collection_ids == [coll.id]
    report = recordings.verify_original(db, store, rec.id)
    assert report.ok and report.computed_sha256 == report.stored_sha256


def test_delete_removes_children_and_their_files(db: Session, store: LocalStorage) -> None:
    from app.db.enums import Derivation

    parent = factories.recording(db, original_key=None)
    child = factories.recording(db, parent_id=parent.id, derivation=Derivation.cleaned)
    for rec in (parent, child):
        path = store.local_path(f"recordings/{rec.public_id}/canonical.flac")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    db.commit()
    child_id = child.public_id  # the row is gone after the delete
    recordings.delete_recording(db, store, parent.public_id)
    assert not any((store.root / "recordings").iterdir())
    assert recordings.repo.by_public_id(db, child_id) is None


def test_label_editing_marks_model_rows_and_splits_and_merges(db: Session) -> None:
    rec = factories.recording(db)
    run = factories.run(db, rec, ModelTask.events)
    model_row = factories.annotation(
        db, rec, 1.0, 5.0, layer=Layer.event, source=Source.model, run_id=run.id, confidence=0.3
    )
    edited = labels.update_annotation(
        db, model_row.public_id, AnnotationUpdate(label="door slam", end_s=4.0)
    )
    assert edited.source == Source.model_edited and edited.end_s == 4.0 and edited.edited_at
    left, right = labels.split_annotation(db, model_row.public_id, 2.5)
    assert (left.end_s, right.start_s, right.end_s) == (2.5, 2.5, 4.0)
    merged = labels.merge_annotations(db, [left.id, right.id])
    assert (merged.start_s, merged.end_s) == (1.0, 4.0)
    with pytest.raises(Invalid):
        labels.split_annotation(db, model_row.public_id, 9.0)
    human = labels.create_annotation(
        db, rec.public_id, AnnotationCreate(start_s=10, end_s=12, label="siren")
    )
    assert human.source == Source.human
    result = labels.bulk(db, BulkRequest(ids=[human.id, merged.id], set=BulkSet(label="noise")))
    assert result.count == 2
    page = labels.list_annotations(db, rec.public_id, layer=None, cursor=None, limit=1)
    assert len(page.items) == 1 and page.next_cursor
    second = labels.list_annotations(
        db, rec.public_id, layer=None, cursor=page.next_cursor, limit=1
    )
    assert second.items[0].id != page.items[0].id
    hits = labels.search(db, "noi%se", layer=None, cursor=None, limit=10)
    assert hits.items == []  # % is matched literally, not as a wildcard


def test_review_queue_lists_low_confidence_model_rows_until_accepted(db: Session) -> None:
    rec = factories.recording(db)
    run = factories.run(db, rec, ModelTask.events)
    low = factories.annotation(
        db, rec, 0, 1, layer=Layer.event, source=Source.model, run_id=run.id, confidence=0.2
    )
    factories.annotation(
        db, rec, 1, 2, layer=Layer.event, source=Source.model, run_id=run.id, confidence=0.9
    )
    queue = labels.review(db, layer=Layer.event, max_confidence=0.5, cursor=None, limit=10)
    assert [i.annotation.id for i in queue.items] == [low.public_id]
    labels.bulk(db, BulkRequest(ids=[low.public_id], accept=True))
    assert (
        labels.review(db, layer=Layer.event, max_confidence=0.5, cursor=None, limit=10).items == []
    )


def test_review_pages_do_not_repeat_rows_of_equal_confidence(db: Session) -> None:
    rec = factories.recording(db)
    run = factories.run(db, rec, ModelTask.events)
    # REAL cannot hold this exactly, so a cursor compared in double precision would repeat rows.
    made = [
        factories.annotation(
            db,
            rec,
            i,
            i + 1,
            layer=Layer.event,
            source=Source.model,
            run_id=run.id,
            confidence=0.41831535,
        ).public_id
        for i in range(3)
    ]
    seen, cursor = [], None
    for _ in range(5):
        page = labels.review(db, layer=Layer.event, max_confidence=0.5, cursor=cursor, limit=1)
        seen += [i.annotation.id for i in page.items]
        cursor = page.next_cursor
        if not cursor:
            break
    assert seen == made


def test_speaker_merge_rejects_self_and_recomputes(db: Session) -> None:
    rec = factories.recording(db)
    run = factories.run(db, rec, ModelTask.diarization)
    a = factories.speaker(db, rec, run, "SPEAKER_00", factories.unit(0))
    b = factories.speaker(db, rec, run, "SPEAKER_01", factories.unit(1))
    factories.annotation(
        db, rec, 0, 4, layer=Layer.speaker, source=Source.model, run_id=run.id, speaker_id=a.id
    )
    factories.annotation(
        db, rec, 4, 6, layer=Layer.speaker, source=Source.model, run_id=run.id, speaker_id=b.id
    )
    with pytest.raises(Invalid):
        speakers.merge_speakers(db, SpeakerMerge(source_ids=[a.public_id], target_id=a.public_id))
    merged = speakers.merge_speakers(
        db, SpeakerMerge(source_ids=[b.public_id], target_id=a.public_id)
    )
    assert merged.segment_count == 2 and merged.speech_s == pytest.approx(6.0)


def test_the_same_voice_in_another_recording_ranks_its_identity_first(db: Session) -> None:
    rec1, rec2 = factories.recording(db), factories.recording(db)
    run1 = factories.run(db, rec1, ModelTask.diarization)
    run2 = factories.run(db, rec2, ModelTask.diarization, like=run1)
    alice1 = factories.speaker(db, rec1, run1, "SPEAKER_00", factories.unit(3, noise=0.05, seed=1))
    bob = factories.speaker(db, rec1, run1, "SPEAKER_01", factories.unit(7))
    alice2 = factories.speaker(db, rec2, run2, "SPEAKER_00", factories.unit(3, noise=0.05, seed=2))
    identities.create_identity(db, IdentityCreate(name="Alice", speaker_ids=[alice1.public_id]))
    identities.create_identity(db, IdentityCreate(name="Bob", speaker_ids=[bob.public_id]))
    found = speakers.matches(db, alice2.public_id, limit=5)
    assert found.identities[0].identity.name == "Alice"
    assert found.identities[0].similarity > found.identities[1].similarity
    with pytest.raises(Conflict):
        identities.create_identity(db, IdentityCreate(name="alice"))


def test_bulk_annotations_may_name_different_columns_and_keep_order(db: Session) -> None:
    rec = factories.recording(db)
    base = {"recording_id": rec.id, "layer": Layer.speech, "source": Source.model}
    ids = analysis_repo.add_annotations(
        db,
        [
            {**base, "start_s": 0.0, "end_s": 1.0, "label": "first"},
            {**base, "start_s": 1.0, "end_s": 2.0, "label": "second", "speaker_id": None},
            {**base, "start_s": 2.0, "end_s": 3.0, "label": "third", "confidence": 0.5},
        ],
    )
    assert [db.get_one(Annotation, i).label for i in ids] == ["first", "second", "third"]


def test_two_runs_finishing_together_leave_one_current(engine: Engine) -> None:
    """Real transactions on two connections; the recording is removed afterwards."""
    with Session(engine) as setup:
        rec = factories.recording(setup)
        key = f"race-{uuid.uuid4().hex}"  # committed for real, so it must not collide
        first = factories.run(setup, rec, ModelTask.enhance, key=f"{key}-a")
        second = factories.run(setup, rec, ModelTask.enhance, key=f"{key}-b")
        setup.commit()
        rec_id, ids = rec.id, (first.id, second.id)

    def finish_second() -> None:
        with Session(engine) as other:
            analysis_repo.make_current(other, ids[1])
            other.commit()

    try:
        with Session(engine) as one, ThreadPoolExecutor(1) as pool:
            analysis_repo.make_current(one, ids[0])  # holds the lock until the commit below
            pending = pool.submit(finish_second)
            time.sleep(0.5)
            one.commit()
            pending.result(timeout=20)  # raises what the other transaction raised
        with Session(engine) as check:
            current = analysis_repo.current_run(check, rec_id, ModelTask.enhance)
            assert current is not None and current.id == ids[1]
    finally:
        with Session(engine) as cleanup:
            cleanup.execute(delete(Recording).where(Recording.id == rec_id))
            cleanup.execute(delete(ModelVersion).where(ModelVersion.model_key.startswith(key)))
            cleanup.commit()


def test_a_new_speaker_pass_moves_the_transcript_to_its_speakers(db: Session) -> None:
    rec = factories.recording(db)
    # A speaker nothing points at any more, left behind by a pass before the previous one.
    stale_run = factories.run(db, rec, ModelTask.diarization)
    factories.speaker(db, rec, stale_run, "SPEAKER_00", factories.unit(2))
    old_run = factories.run(db, rec, ModelTask.diarization)
    old = factories.speaker(db, rec, old_run, "SPEAKER_00", factories.unit(0))
    analysis_repo.make_current(db, old_run.id)
    text_run = factories.run(db, rec, ModelTask.transcription)
    line = factories.annotation(
        db,
        rec,
        1.0,
        2.0,
        layer=Layer.transcript,
        source=Source.model,
        run_id=text_run.id,
        speaker_id=old.id,
    )
    word = TranscriptWord(
        annotation_id=line.id, idx=0, start_s=1.0, end_s=2.0, word="hello", speaker_id=old.id
    )
    db.add(word)
    analysis_repo.make_current(db, text_run.id)

    new_run = factories.run(db, rec, ModelTask.diarization)
    result = Diarization(
        turns=[Turn(0.0, 3.0, "SPEAKER_00")],
        overlaps=[],
        embeddings={"SPEAKER_00": factories.unit(1)},
    )
    write_diarization(db, rec.id, new_run.id, result)
    analysis_repo.make_current(db, new_run.id)
    db.expire_all()

    speakers = list(db.scalars(select(Speaker).where(Speaker.recording_id == rec.id)))
    assert [s.run_id for s in speakers] == [new_run.id]
    assert db.get_one(Annotation, line.id).speaker_id == speakers[0].id
    assert db.get_one(TranscriptWord, word.id).speaker_id == speakers[0].id


def test_taking_a_speaker_away_moves_the_old_identity_centroid(db: Session) -> None:
    rec = factories.recording(db)
    run = factories.run(db, rec, ModelTask.diarization)
    a = factories.speaker(db, rec, run, "SPEAKER_00", factories.unit(0))
    b = factories.speaker(db, rec, run, "SPEAKER_01", factories.unit(1))
    old = identities.create_identity(
        db, IdentityCreate(name="Old", speaker_ids=[a.public_id, b.public_id])
    )
    identities.create_identity(db, IdentityCreate(name="New", speaker_ids=[a.public_id]))
    row = db.scalars(select(Identity).where(Identity.public_id == old.id)).one()
    assert row.centroid is not None
    assert list(map(float, row.centroid)) == pytest.approx(factories.unit(1), abs=1e-5)

    c = factories.speaker(db, rec, run, "SPEAKER_02", factories.unit(2))
    c.display_name = "Carol"  # else she would get the link
    speakers.merge_speakers(db, SpeakerMerge(source_ids=[b.public_id], target_id=c.public_id))
    db.refresh(row)
    assert row.centroid is None
