"""Every repository query uses its index (database.md: an index and a query-plan test per query).

Each repository function runs once while a listener captures its SQL; the statement is then
EXPLAINed with sequential scans disabled and the plan must name the expected index (for the two
ILIKE searches on a small table the planner may prefer the order index with a filter over the
trigram index, so any index of that table passes; no sequential scan ever does). Speaker match
must go through the vchordrq index (plan 6: Speaker match).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from app.core.errors import Invalid
from app.db.enums import JobKind, JobStatus, Layer, ModelTask, Source
from app.db.models import (
    Annotation,
    Collection,
    Identity,
    Job,
    Recording,
    RecordingQuestion,
    Speaker,
)
from app.repositories import analysis as analysis_repo
from app.repositories import jobs as jobs_repo
from app.repositories import labels as labels_repo
from app.repositories import loudness as loudness_repo
from app.repositories import paging
from app.repositories import quality as quality_repo
from app.repositories import recordings as rec_repo
from app.repositories import speakers as speakers_repo
from app.repositories import voiceprints as voiceprints_repo
from tests.db import factories

pytestmark = pytest.mark.db


@contextmanager
def captured(db: Session) -> Iterator[list[tuple[str, Any]]]:
    seen: list[tuple[str, Any]] = []
    conn = db.connection()

    def grab(_conn: Any, _cursor: Any, statement: str, params: Any, _ctx: Any, _many: bool) -> None:
        if statement.lstrip().upper().startswith(("SELECT", "WITH", "UPDATE", "INSERT")):
            seen.append((statement, params))

    event.listen(conn, "before_cursor_execute", grab)
    try:
        yield seen
    finally:
        event.remove(conn, "before_cursor_execute", grab)


def plan_of(db: Session, call: Callable[[], object]) -> str:
    with captured(db) as seen:
        call()
    assert seen, "the repository function ran no query"
    statement, params = seen[-1]
    raw = db.connection().connection.dbapi_connection
    assert raw is not None
    with raw.cursor() as cur:
        cur.execute("SET LOCAL enable_seqscan = off")
        cur.execute("EXPLAIN (FORMAT JSON) " + statement, params)
        row = cur.fetchone()
    assert row is not None
    return json.dumps(row[0])


@pytest.fixture
def seeded(db: Session) -> dict[str, Any]:
    recs = [factories.recording(db) for _ in range(30)]
    run = factories.run(db, recs[0], ModelTask.diarization)
    spk = factories.speaker(db, recs[0], run, "SPEAKER_00", factories.unit(1))
    person = Identity(name=f"person {uuid4()}", verified=False)
    db.add(person)
    db.flush()
    spk.identity_id = person.id
    # A library's speakers and runs, most of them of nobody.
    for r in recs[1:]:
        passes = [
            factories.run(db, r, kind, like=run) for kind in (ModelTask.diarization, ModelTask.vad)
        ]
        for n in range(4):
            factories.speaker(db, r, passes[0], f"SPEAKER_{n:02d}", factories.unit(n, noise=0.1))
        passes[0].is_current = passes[1].is_current = True
    for i, r in enumerate(recs[:5]):
        factories.annotation(
            db,
            r,
            0.0,
            1.0 + i,
            layer=Layer.event,
            source=Source.model,
            confidence=0.2,
            label="dog bark",
        )
    # A library's mix, so that each query's own index is clearly the cheapest: on a handful of
    # identical rows the planner picks between usable indexes by chance and the test flickers.
    layers = list(Layer)
    sources = list(Source)
    db.add_all(
        Annotation(
            recording_id=r.id,
            layer=layers[(i + j) % len(layers)],
            source=sources[(i * 7 + j) % len(sources)],
            start_s=float(j),
            end_s=float(j) + 0.5,
            label=f"label {j % 13}",
            confidence=((i * 31 + j * 17) % 100) / 100,
            attrs={},
        )
        for i, r in enumerate(recs)
        for j in range(40)
    )
    db.flush()
    db.execute(text("ANALYZE"))
    return {"recs": recs, "spk": spk, "space": run.model_version_id, "person": person.id}


CASES: dict[str, tuple[str, Callable[[Session, dict[str, Any]], object]]] = {
    "recordings page": (
        "ix_recordings_created_at_id",
        lambda db, _s: rec_repo.list_page(
            db,
            collection_id=None,
            status=None,
            derivation=None,
            q=None,
            after=uuid4(),
            limit=50,
        ),
    ),
    "recordings by hash": (
        "uq_recordings_source_sha256_original",
        lambda db, s: rec_repo.original_by_sha(db, s["recs"][3].source_sha256),
    ),
    "recordings name search": (
        "ix_recordings_",
        lambda db, _s: rec_repo.list_page(
            db, collection_id=None, status=None, derivation=None, q="rec 1", after=None, limit=50
        ),
    ),
    "collections of a new version": (
        "ix_collection_recordings_recording_id",
        lambda db, s: rec_repo.copy_collections(db, s["recs"][0].id, s["recs"][1].id),
    ),
    "whether the loudness is known": (
        "pk_recording_loudness",
        lambda db, s: loudness_repo.is_known(db, s["recs"][0].id),
    ),
    "the models of the sound's ratings": (
        "uq_analysis_runs_current",
        lambda db, s: quality_repo.sound_models(db, [r.id for r in s["recs"][:2]]),
    ),
    "recording families": (
        "ix_recordings_parent_id",
        lambda db, s: rec_repo.families(db, [r.public_id for r in s["recs"][:2]]),
    ),
    "annotations of a recording": (
        "ix_annotations_recording_layer_start",
        lambda db, s: labels_repo.list_page(
            db, s["recs"][0].id, layer=Layer.event, after=None, limit=200
        ),
    ),
    "review queue": (
        "ix_annotations_review",
        lambda db, _s: labels_repo.review_page(
            db, layer=Layer.event, max_confidence=0.6, after=None, limit=50
        ),
    ),
    "label search": (
        "_annotations",
        lambda db, _s: labels_repo.search_page(db, "bark", layer=None, after=None, limit=50),
    ),
    "jobs page": (
        "ix_jobs_created_at_id",
        lambda db, _s: jobs_repo.list_page(
            db,
            status=None,
            recording_id=None,
            kind=None,
            after=uuid4(),
            limit=50,
        ),
    ),
    "recent jobs of a kind": (
        "ix_jobs_created_at_id",
        lambda db, _s: jobs_repo.recent_params(db, JobKind.understand),
    ),
    "jobs of a recording": (
        "ix_jobs_recording_created_at",
        lambda db, s: jobs_repo.ingest_job_of(db, s["recs"][0].id),
    ),
    "open jobs of recordings": (
        "ix_jobs_recording_created_at",
        lambda db, s: jobs_repo.open_ids_for_recordings(db, [s["recs"][0].id]),
    ),
    "children counts of a batch": (
        "ix_jobs_parent_job_id_id",
        lambda db, _s: jobs_repo.child_counts(db, 10**9),
    ),
    "unstarted children of a batch": (
        "ix_jobs_parent_job_id_id",
        lambda db, _s: jobs_repo.unstarted_children(db, 10**9, 8),
    ),
    "first failed child of a batch": (
        "ix_jobs_parent_job_id_id",
        lambda db, _s: jobs_repo.first_unsuccessful_child(db, 10**9),
    ),
    "speaker match": (
        "ix_speakers_embedding_vchordrq",
        lambda db, s: speakers_repo.nearest_speakers(
            db, factories.unit(1), spaces=[s["space"]], exclude_recording=-1, limit=5
        ),
    ),
    "identity match": (
        "ix_identities_centroid_vchordrq",
        lambda db, s: speakers_repo.nearest_identities(
            db, factories.unit(1), spaces=[s["space"]], limit=5
        ),
    ),
    "centroids of people": (
        "ix_speakers_identity_id",
        lambda db, s: voiceprints_repo.write_centroids(db, [s["person"]]),
    ),
    "people to lock": (
        "pk_identities",
        lambda db, s: speakers_repo.lock_identities(db, [s["person"], 0]),
    ),
    "people of recordings": (
        "uq_speakers_recording_id",
        lambda db, s: speakers_repo.people_of(db, [s["recs"][0].id]),
    ),
    "recordings of speakers": (
        "uq_speakers_public_id",
        lambda db, s: speakers_repo.recordings_of(db, [s["spk"].public_id]),
    ),
    "recordings to lock": (
        "pk_recordings",
        lambda db, s: analysis_repo.lock_recordings(db, [r.id for r in s["recs"][:2]]),
    ),
    "marks of a speaker": (
        "ix_annotations_speaker_id",
        lambda db, s: speakers_repo.is_marked(db, s["spk"].id),
    ),
    "words of a speaker": (
        "ix_transcript_words_speaker_id",
        lambda db, s: speakers_repo.is_marked(db, s["spk"].id),
    ),
    "turns of kept speakers": (
        "ix_annotations_speaker_id",
        lambda db, s: speakers_repo.count_turns_again(db, s["recs"][1].id, except_run=0),
    ),
    "the open batch": (
        "ix_jobs_status_created_at",
        lambda db, _s: jobs_repo.the_open_batch(db, "old_voiceprints"),
    ),
    "newest space": (
        "ix_analysis_runs_current_diarization",
        lambda db, _s: voiceprints_repo.newest(db, by_engine=True),
    ),
    "recordings of an older space, counted": (
        "ix_analysis_runs_current_diarization",
        lambda db, s: voiceprints_repo.count_outside(db, [s["space"]]),
    ),
    "recordings of an older space": (
        "ix_analysis_runs_current_diarization",
        lambda db, s: voiceprints_repo.recordings_outside(db, [s["space"]]),
    ),
    "space of speakers": (
        "pk_speakers",
        lambda db, s: voiceprints_repo.of_speakers(db, [s["spk"].id]),
    ),
    "turns made by hand": (
        "ix_annotations_recording_layer_start",
        lambda db, s: analysis_repo.turns_by_hand(db, s["recs"][0].id),
    ),
    "the runs that made recordings": (
        "pk_analysis_runs",
        lambda db, s: rec_repo.making_runs(db, [s["spk"].run_id]),
    ),
    "speakers of a recording": (
        "uq_speakers_recording_id",
        lambda db, s: speakers_repo.of_recording(db, s["recs"][0].id),
    ),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_query_uses_its_index(
    db: Session, seeded: dict[str, Any], name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A cursor standing before every row, without adding rows that would change the planner's
    # statistics; the lookup of the cursor's row has its own plan test below.
    for repo in (rec_repo, jobs_repo):
        monkeypatch.setattr(repo, "cursor_row", lambda *_: (datetime.now(UTC), 10**9))
    index, call = CASES[name]
    plan = plan_of(db, lambda: call(db, seeded))
    assert "Seq Scan" not in plan, f"{name}: sequential scan in {plan}"
    assert index in plan, f"{name}: expected {index} in the plan, got {plan}"


def test_how_a_page_of_recordings_was_made_is_one_query(
    db: Session, seeded: dict[str, Any]
) -> None:
    ids = [factories.run(db, r, ModelTask.separation).id for r in seeded["recs"]]
    with captured(db) as seen:
        found = rec_repo.making_runs(db, ids)
    assert set(found) == set(ids) and len(seen) == 1


def test_stale_job_reaper_uses_the_status_index(db: Session) -> None:
    rec = factories.recording(db)
    db.add(
        Job(kind=JobKind.vad, status=JobStatus.queued, recording_id=rec.id, params={}, result={})
    )
    db.flush()
    now = datetime.now(UTC)
    plan = plan_of(
        db,
        lambda: jobs_repo.stale_ids(
            db,
            queued_before=now,
            running_before=now,
            queued_kinds=[JobKind.vad],
            untimed=[JobKind.batch],
            limit=10,
        ),
    )
    assert "ix_jobs_status_created_at" in plan


def test_the_look_for_lost_engine_jobs_uses_the_status_index(db: Session) -> None:
    rec = factories.recording(db)
    ran = {"kind": JobKind.understand, "recording_id": rec.id, "params": {}, "result": {}}
    db.add_all(
        [
            Job(status=JobStatus.running, celery_id="t1", **ran),
            Job(status=JobStatus.running, **ran),
            Job(status=JobStatus.queued, celery_id="t2", **ran),
            Job(status=JobStatus.running, celery_id="t3", **(ran | {"kind": JobKind.vad})),
        ]
    )
    db.flush()
    found: list[dict[int, str]] = []
    plan = plan_of(
        db, lambda: found.append(jobs_repo.running_tasks(db, [JobKind.understand], limit=10))
    )
    assert "ix_jobs_status_created_at" in plan and "Seq Scan" not in plan
    assert [set(tasks.values()) for tasks in found] == [{"t1"}]


@pytest.mark.parametrize(
    "model",
    [Annotation, Collection, Identity, Job, Recording, RecordingQuestion, Speaker],
    ids=lambda m: m.__tablename__,
)
def test_the_cursor_lookup_uses_the_public_id_index(db: Session, model: type[Any]) -> None:
    def lookup() -> None:
        with pytest.raises(Invalid):
            paging.cursor_row(db, model, uuid4(), model.id)

    assert f"uq_{model.__tablename__}_public_id" in plan_of(db, lookup)
