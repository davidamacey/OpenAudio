"""Understanding features against the real schema (understanding plan 3.2, A6-A11): the re-run rule
for windows and matches, search ranking and exclusion, quality deltas, matches in both directions,
questions and their paging, the clean follow-up and the backfill."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.cli.backfill import queue
from app.core.config import get_settings
from app.core.errors import Conflict, Invalid
from app.db.enums import AskEngine, Derivation, JobKind, MatchKind, ModelTask, RequestedVia
from app.db.models import AudioWindow, Job, RecordingMatch
from app.repositories import analysis as analysis_repo
from app.repositories import matches as matches_repo
from app.repositories import quality as quality_repo
from app.repositories import questions as questions_repo
from app.repositories import search as search_repo
from app.schemas.understanding import AskRequest, SimilarRequest
from app.services import ask, matches, quality, search, views, work
from app.workers.handlers.editing import _queue_quality
from tests.db import factories
from tests.db.test_query_plans import plan_of

pytestmark = pytest.mark.db
DIM = 960


def windows(db: Session, rec_id: int, run_id: int, spec: list[tuple[float, int]]) -> None:
    """Windows of 10 s starting at each time, embedded as the unit vector of an axis."""
    search_repo.add_windows(
        db, rec_id, run_id, [(t, t + 10.0, factories.unit(axis, DIM)) for t, axis in spec]
    )


def test_a_new_embed_run_replaces_the_old_windows(db: Session) -> None:
    rec = factories.recording(db)
    first = factories.run(db, rec, ModelTask.audio_embedding)
    windows(db, rec.id, first.id, [(0, 1), (5, 1)])
    analysis_repo.make_current(db, first.id)
    second = factories.run(db, rec, ModelTask.audio_embedding)
    windows(db, rec.id, second.id, [(0, 2)])
    analysis_repo.make_current(db, second.id)
    runs = db.scalars(select(AudioWindow.run_id).where(AudioWindow.recording_id == rec.id)).all()
    assert runs == [second.id]


def test_search_groups_ranges_and_similar_excludes_the_query(db: Session) -> None:
    dog, other, car = (factories.recording(db, duration_s=60.0) for _ in range(3))
    for rec, spec in (
        (dog, [(0, 1), (5, 1), (30, 2)]),
        (other, [(10, 1), (40, 3)]),
        (car, [(0, 2)]),
    ):
        run = factories.run(db, rec, ModelTask.audio_embedding)
        windows(db, rec.id, run.id, spec)
    found = search.search(db, factories.unit(1, DIM), collection=None, limit=5)
    top = found.items[0]
    assert top.recording.id == dog.public_id
    assert (top.ranges[0].start_s, top.ranges[0].end_s) == (0.0, 15.0)
    like = search.similar(
        db, SimilarRequest(recording_id=dog.public_id, start_s=0, end_s=15, limit=5)
    )
    assert like.items[0].recording.id == other.public_id
    assert all(
        not (h.recording.id == dog.public_id and r.start_s < 15)
        for h in like.items
        for r in h.ranges
    )


def test_similar_needs_indexed_windows(db: Session) -> None:
    rec = factories.recording(db)
    with pytest.raises(Conflict, match="embed"):
        search.similar(db, SimilarRequest(recording_id=rec.public_id, start_s=0, end_s=5))


def test_quality_shows_the_parent_and_the_change(db: Session) -> None:
    parent = factories.recording(db)
    child = factories.recording(db, parent_id=parent.id, derivation=Derivation.cleaned)
    for rec, mos, pq in ((parent, 2.5, 5.0), (child, 3.4, 6.5)):
        run = factories.run(db, rec, ModelTask.quality)
        quality_repo.upsert(
            db,
            rec.id,
            run.id,
            {
                "speech_mos": mos,
                "aes_pq": pq,
                "speech_s": 30.0,
                "scorer": "distillmos",
                "windows": [{"start_s": 0, "end_s": 10, "speech_mos": mos}],
            },
        )
    db.flush()
    out = quality.recording_quality(db, child.public_id)
    assert out.current is not None and out.parent is not None and out.delta is not None
    assert out.delta.speech_mos == pytest.approx(0.9, abs=0.01)
    assert out.current.windows[0].speech_mos == pytest.approx(3.4, abs=0.01)
    assert views.recording(db, child).speech_mos == pytest.approx(3.4, abs=0.01)


def test_clean_follow_up_scores_the_child_and_an_unscored_parent(
    db: Session, sent: list[tuple[str, str, int]]
) -> None:
    parent = factories.recording(db)
    child = factories.recording(db, parent_id=parent.id, derivation=Derivation.cleaned)
    _queue_quality(db, child.id, parent.id)
    db.commit()
    jobs = db.scalars(select(Job).where(Job.kind == JobKind.analyze)).all()
    assert {j.recording_id for j in jobs} == {parent.id, child.id}
    assert [name for name, _q, _id in sent] == ["openaudio.vad", "openaudio.vad"]


def test_matches_replace_both_directions_and_count_duplicates(db: Session) -> None:
    a, b, c = (factories.recording(db) for _ in range(3))
    run_b = factories.run(db, b, ModelTask.fingerprint)
    row = {"start_s": 0.0, "end_s": 59.0, "other_start_s": 1.0, "other_end_s": 60.0, "score": 0.98}
    matches_repo.replace_for(
        db,
        b.id,
        run_b.id,
        [
            {**row, "recording_id": b.id, "other_recording_id": a.id, "kind": MatchKind.duplicate},
            {**row, "recording_id": a.id, "other_recording_id": b.id, "kind": MatchKind.duplicate},
        ],
    )
    run_c = factories.run(db, c, ModelTask.fingerprint)
    matches_repo.replace_for(db, c.id, run_c.id, [])
    db.flush()
    listed = matches.recording_matches(db, a.public_id, limit=10)
    assert [(m.other.id, m.kind) for m in listed.items] == [(b.public_id, MatchKind.duplicate)]
    assert views.recording(db, a).duplicate_count == 1
    db.refresh(b)
    assert b.fingerprinted_at is not None
    matches_repo.replace_for(db, a.id, factories.run(db, a, ModelTask.fingerprint).id, [])
    assert db.scalars(select(RecordingMatch)).all() == []


def test_a_long_match_list_keeps_the_duplicates_and_counts_the_rest(db: Session) -> None:
    rec, dup, near, far = (factories.recording(db) for _ in range(4))
    run = factories.run(db, rec, ModelTask.fingerprint)
    row = {"start_s": 0.0, "end_s": 12.0, "other_start_s": 0.0, "other_end_s": 12.0}
    matches_repo.replace_for(
        db,
        rec.id,
        run.id,
        [
            {**row, "recording_id": rec.id, "other_recording_id": o.id, "kind": k, "score": s}
            for o, k, s in (
                (near, MatchKind.overlap, 0.9),
                (far, MatchKind.overlap, 0.8),
                (dup, MatchKind.duplicate, 0.5),
            )
        ],
    )
    listed = matches.recording_matches(db, rec.public_id, limit=2)
    assert [m.other.id for m in listed.items] == [dup.public_id, near.public_id]
    assert listed.omitted == 1


def test_unknown_or_unready_ids_are_not_indexed_originals(db: Session) -> None:
    rec = factories.recording(db)
    found = matches_repo.indexed_originals(db, [str(rec.public_id), str(uuid.uuid4()), "rec-a"])
    assert list(found) == [str(rec.public_id)]


def test_asking_the_read_engine_makes_a_question_and_a_cpu_job(
    db: Session, sent: list[tuple[str, str, int]]
) -> None:
    settings = get_settings().model_copy(update={"text_llm_url": "http://llm.test/v1"})
    rec = factories.recording(db, duration_s=900.0)
    out = ask.ask(
        db,
        settings,
        rec.public_id,
        AskRequest(question="  Who speaks first? ", engine=AskEngine.read),
        via=RequestedVia.ui,
    )
    assert out.question.question == "Who speaks first?"
    assert out.question.label.startswith("AI answer from the analysis")
    assert out.job.kind == JobKind.ask_text and sent[-1][:2] == ("openaudio.ask_text", "cpu")
    assert out.job.params["question_id"] == str(out.question.id)
    page = ask.questions(db, rec.public_id, cursor=None, limit=1)
    assert page.items[0].id == out.question.id and page.items[0].status is not None


def test_the_listen_engine_needs_its_model_and_a_short_range(db: Session) -> None:
    rec = factories.recording(db, duration_s=900.0)
    no_store = get_settings().model_copy(update={"model_store_dir": Path("/nonexistent")})
    with pytest.raises(Conflict, match="listen engine is not ready"):
        ask.ask(
            db,
            no_store,
            rec.public_id,
            AskRequest(question="q", engine=AskEngine.listen),
            via=RequestedVia.ui,
        )
    params = ask.AskParams(question="q")
    with pytest.raises(Invalid, match="at most 600 s") as caught:
        ask.check_range(get_settings(), rec, params, AskEngine.listen)
    assert caught.value.code == "range_too_long"
    ask.check_range(get_settings(), rec, params, AskEngine.read)


def test_questions_page_newest_first_with_a_cursor(db: Session, sent: list) -> None:
    settings = get_settings().model_copy(update={"text_llm_url": "http://llm.test/v1"})
    rec = factories.recording(db)
    for asked in ("one", "two", "three"):
        ask.ask(db, settings, rec.public_id, AskRequest(question=asked), via=RequestedVia.ui)
    first = ask.questions(db, rec.public_id, cursor=None, limit=2)
    rest = ask.questions(db, rec.public_id, cursor=first.next_cursor, limit=2)
    assert [q.question for q in first.items + rest.items] == ["three", "two", "one"]
    assert rest.next_cursor is None


def test_backfill_queues_one_batch_with_a_chain_per_recording(db: Session, sent: list) -> None:
    recs = [factories.recording(db) for _ in range(3)]
    factories.recording(db, parent_id=recs[0].id, derivation=Derivation.cleaned)
    job_id, count = queue(db, ["fingerprint", "quality"], originals_only=True)
    db.commit()
    assert count >= 3
    assert [name for name, *_ in sent] == ["openaudio.fan_out_batch"]
    batch = db.scalars(select(Job).where(Job.public_id == uuid.UUID(job_id))).one()
    work.expand_batch(db, batch.id, frozenset())
    db.commit()
    chains = db.scalars(select(Job).where(Job.parent_job_id == batch.id)).all()
    assert len(chains) == count and all(c.kind == JobKind.analyze for c in chains)
    assert {name for name, *_ in sent[1:]} == {"openaudio.vad"}
    assert len(sent) - 1 == min(count, get_settings().batch_wave_size)


@pytest.fixture
def indexed(db: Session) -> dict[str, int]:
    # Each its own time, as real ones have: with one time for all (this transaction's), PostgreSQL 18
    # reads an id as cheaply by skip scan of ix_recordings_created_at_id as by the primary key.
    first = datetime(2026, 1, 1, tzinfo=UTC)
    recs = [factories.recording(db, created_at=first + timedelta(days=n)) for n in range(20)]
    for i, rec in enumerate(recs):
        run = factories.run(db, rec, ModelTask.audio_embedding)
        windows(db, rec.id, run.id, [(t * 5.0, i % 50) for t in range(20)])
    fp = factories.run(db, recs[0], ModelTask.fingerprint)
    matches_repo.replace_for(
        db,
        recs[0].id,
        fp.id,
        [
            {
                "recording_id": recs[0].id,
                "other_recording_id": recs[1].id,
                "kind": MatchKind.overlap,
                "start_s": 0.0,
                "end_s": 12.0,
                "other_start_s": 3.0,
                "other_end_s": 15.0,
                "score": 0.4,
            }
        ],
    )
    db.flush()
    db.execute(text("ANALYZE"))
    return {"rec": recs[0].id}


PLANS = {
    "search top k": (
        "ix_audio_windows_embedding_vchordrq",
        lambda db, _s: search_repo.nearest(db, factories.unit(3, DIM), k=50),
    ),
    "windows of a range": (
        "ix_audio_windows_recording_id_start_s",
        lambda db, s: search_repo.in_range(db, s["rec"], 10.0, 30.0),
    ),
    "matches of a recording": (
        "ix_recording_matches_recording_id_kind",
        lambda db, s: matches_repo.of_recording(db, s["rec"], limit=50),
    ),
    "recordings a run's matches name": (
        "pk_recordings",
        lambda db, s: matches_repo.lock_existing(db, [s["rec"]]),
    ),
    "duplicate counts": (
        "ix_recording_matches_recording_id_kind",
        lambda db, s: matches_repo.duplicate_counts(db, [s["rec"]]),
    ),
    "questions page": (
        "ix_recording_questions_recording_created",
        lambda db, s: questions_repo.page(db, s["rec"], after=None, limit=50),
    ),
}


@pytest.mark.parametrize("name", sorted(PLANS))
def test_new_queries_use_their_index(db: Session, indexed: dict[str, int], name: str) -> None:
    index, call = PLANS[name]
    plan = plan_of(db, lambda: call(db, indexed))
    assert "Seq Scan" not in plan, f"{name}: sequential scan in {plan}"
    assert index in plan, f"{name}: expected {index} in the plan, got {plan}"
