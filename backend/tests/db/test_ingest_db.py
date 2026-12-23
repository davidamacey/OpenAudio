"""Upload and ingest outcomes against the real schema (hardening plan, lane A items 4-6): a failed
ingest fails its recording and a re-upload ingests it again; the web upload and the /v1 tool share
one dedupe rule; two inserts of one file return the first recording. The same rules without a
database are in tests/test_ingest_rules.py."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import Conflict
from app.db.enums import JobKind, JobStatus, RecordingStatus, RequestedVia
from app.db.models import Job, Recording
from app.jobs import flow
from app.repositories import recordings as rec_repo
from app.schemas.recordings import CleanRequest, IngestAccepted
from app.schemas.tool import ToolUpload
from app.services import ingest, tool
from app.storage.local import LocalStorage

pytestmark = pytest.mark.db
DATA = b"RIFF-lane-a-same-file"


@pytest.fixture
def store(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path / "media")


@pytest.fixture
def settings(store: LocalStorage) -> Settings:
    return get_settings().model_copy(update={"scratch_dir": store.root.parent / "scratch"})


def _upload(db: Session, store: LocalStorage, settings: Settings) -> IngestAccepted:
    return ingest.accept_upload(
        db,
        store,
        settings,
        io.BytesIO(DATA),
        "take.wav",
        collection_id=None,
        analyze=False,
        via=RequestedVia.ui,
    )


def _tool_upload(db: Session, store: LocalStorage, settings: Settings) -> None:
    tool.submit_upload(
        db, store, settings, ToolUpload(operation="clean"), io.BytesIO(DATA), "take.wav"
    )


def _ingest_jobs(db: Session, recording_id: int) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(Job)
            .where(Job.recording_id == recording_id, Job.kind == JobKind.ingest)
        )
        or 0
    )


def _no_scratch(settings: Settings) -> bool:
    return not settings.scratch_dir.exists() or not any(settings.scratch_dir.iterdir())


@pytest.fixture
def no_model_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """The tool refuses operations whose model is not in the store; these tests need no model."""
    monkeypatch.setattr(tool, "_validate", lambda *_: (tool.OPERATIONS["clean"], CleanRequest()))


def _rec(db: Session, accepted: IngestAccepted) -> Recording:
    assert accepted.recording is not None
    rec = rec_repo.by_public_id(db, accepted.recording.id)
    assert rec is not None
    return rec


def _job_id(db: Session, accepted: IngestAccepted) -> int:
    row = db.scalars(select(Job).where(Job.public_id == accepted.job.id)).one()
    return row.id


def test_a_failed_ingest_fails_its_recording_and_a_reupload_ingests_it_again(
    db: Session, store: LocalStorage, settings: Settings, sent: list
) -> None:
    first = _upload(db, store, settings)
    rec = _rec(db, first)
    job = db.get(Job, _job_id(db, first))
    assert job is not None
    flow.finish(db, job, JobStatus.failed, error="OSError: No space left on device")
    db.commit()
    db.refresh(rec)
    assert rec.status == RecordingStatus.failed and "No space" in (rec.error or "")
    again = _upload(db, store, settings)
    db.refresh(rec)
    assert again.job.id != first.job.id and again.job.kind == JobKind.ingest
    assert rec.status == RecordingStatus.ingesting and _ingest_jobs(db, rec.id) == 2
    assert [name for name, *_ in sent] == ["openaudio.ingest", "openaudio.ingest"]
    assert _no_scratch(settings)


def test_upload_then_tool_upload_of_one_file_make_one_ingest_job(
    db: Session, store: LocalStorage, settings: Settings, sent: list, no_model_check: None
) -> None:
    rec = _rec(db, _upload(db, store, settings))
    with pytest.raises(Conflict, match="being ingested"):
        _tool_upload(db, store, settings)
    db.rollback()
    assert _ingest_jobs(db, rec.id) == 1 and _no_scratch(settings)


def test_tool_upload_then_upload_of_one_file_make_one_ingest_job(
    db: Session, store: LocalStorage, settings: Settings, sent: list, no_model_check: None
) -> None:
    _tool_upload(db, store, settings)
    accepted = _upload(db, store, settings)
    rec = _rec(db, accepted)
    assert _ingest_jobs(db, rec.id) == 1 and accepted.job.kind == JobKind.ingest
    assert accepted.job.parent_id is not None, "the tool pipeline's ingest step is returned"
    assert _no_scratch(settings)


def test_a_second_insert_of_one_file_returns_the_first_recording(
    db: Session,
    store: LocalStorage,
    settings: Settings,
    sent: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _rec(db, _upload(db, store, settings))
    real = rec_repo.original_by_sha
    looks = iter([None])  # the second upload looked before the first one committed

    def racing(session: Session, sha: str) -> Recording | None:
        return next(looks, real(session, sha))

    monkeypatch.setattr(rec_repo, "original_by_sha", racing)
    again = _upload(db, store, settings)
    assert again.recording is not None and again.recording.id == first.public_id
    count = db.scalar(select(func.count()).select_from(Recording).where(Recording.id == first.id))
    assert count == 1 and _ingest_jobs(db, first.id) == 1
    assert _no_scratch(settings)
