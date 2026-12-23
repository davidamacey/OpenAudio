"""Upload and ingest outcomes against the real schema (hardening plan, lane A items 4-6): a failed
ingest fails its recording and a re-upload ingests it again; the web upload and the /v1 tool share
one dedupe rule; two inserts of one file return the first recording. The same rules without a
database are in tests/test_ingest_rules.py."""

from __future__ import annotations

import hashlib
import io
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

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
from app.services import jobs as jobs_service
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


def test_retrying_an_old_failed_ingest_after_a_reupload_ingests_nothing(
    db: Session, store: LocalStorage, settings: Settings, sent: list
) -> None:
    """A failed ingest, then a re-upload that is ingesting it again: retrying the old job finds
    the recording ingesting on the locked row and is refused; once ready, likewise."""
    first = _upload(db, store, settings)
    rec = _rec(db, first)
    job = db.get(Job, _job_id(db, first))
    assert job is not None
    flow.finish(db, job, JobStatus.failed, error="OSError: No space left on device")
    db.commit()
    _upload(db, store, settings)
    for status in (RecordingStatus.ingesting, RecordingStatus.ready):
        rec.status = status
        db.commit()
        with pytest.raises(Conflict):
            jobs_service.retry_job(db, first.job.id)
        db.rollback()
        db.refresh(rec)
        assert rec.status == status and _ingest_jobs(db, rec.id) == 2
    assert len(sent) == 2, "the first upload and the re-upload; no retry"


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

    def racing(session: Session, sha: str, **kw: bool) -> Recording | None:
        return next(looks, real(session, sha, **kw))

    monkeypatch.setattr(rec_repo, "original_by_sha", racing)
    again = _upload(db, store, settings)
    assert again.recording is not None and again.recording.id == first.public_id
    count = db.scalar(select(func.count()).select_from(Recording).where(Recording.id == first.id))
    assert count == 1 and _ingest_jobs(db, first.id) == 1
    assert _no_scratch(settings)


# --- review item 4: one decision per file, on the locked row -------------------------------------


def test_two_reuploads_of_a_failed_file_at_once_make_one_ingest_job(
    committed: Callable[[], Session],
    store: LocalStorage,
    settings: Settings,
    sent: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The first re-upload holds the row while it queues its ingest; the second reads the row in
    the meantime. Read under a lock it waits, sees `ingesting` and queues nothing."""
    db = committed()
    first = _upload(db, store, settings)
    rec = _rec(db, first)
    job = db.get(Job, _job_id(db, first))
    assert job is not None
    flow.lock_lineage(db, job.id)
    flow.finish(db, job, JobStatus.failed, error="disk full")
    db.commit()
    first_holding, second_reading, second_read = (threading.Event() for _ in range(3))
    real_read, real_new = rec_repo.original_by_sha, ingest._new_ingest

    def read(session: Session, sha: str, **kw: Any) -> Recording | None:
        if threading.current_thread().name.startswith("second"):
            second_reading.set()
            try:
                return real_read(session, sha, **kw)
            finally:
                second_read.set()
        return real_read(session, sha, **kw)

    def new_ingest(*args: Any) -> Job:
        first_holding.set()
        second_reading.wait(timeout=10)
        second_read.wait(timeout=1)  # with the lock the second read cannot finish meanwhile
        return real_new(*args)

    monkeypatch.setattr(rec_repo, "original_by_sha", read)
    monkeypatch.setattr(ingest, "_new_ingest", new_ingest)

    def reupload(_: int) -> None:
        _upload(committed(), store, settings)

    with ThreadPoolExecutor(1, thread_name_prefix="first") as one:
        done = one.submit(reupload, 1)
        assert first_holding.wait(timeout=10)
        with ThreadPoolExecutor(1, thread_name_prefix="second") as two:
            two.submit(reupload, 2).result(timeout=30)
        done.result(timeout=30)
    check = committed()
    assert _ingest_jobs(check, rec.id) == 2, "the failed one and exactly one new"
    final = check.get(Recording, rec.id)
    assert final is not None and final.status == RecordingStatus.ingesting


@pytest.mark.parametrize(
    ("upload_ends", "outcome"),
    [(RecordingStatus.ready, "duplicate"), (RecordingStatus.ingesting, "not_ready")],
)
def test_a_url_import_racing_an_upload_of_the_same_bytes(
    committed: Callable[[], Session],
    store: LocalStorage,
    tmp_path: Path,
    sent: list,
    monkeypatch: pytest.MonkeyPatch,
    upload_ends: RecordingStatus,
    outcome: str,
) -> None:
    """The import looked before the upload committed, so its insert meets the upload's row on the
    unique index: it ends as a duplicate of a ready file (or not_ready), never an IntegrityError."""
    sha, size = hashlib.sha256(DATA).hexdigest(), len(DATA)
    upload_staged, download = tmp_path / "upload", tmp_path / "download"
    upload_staged.write_bytes(DATA)
    download.write_bytes(DATA)
    inserting = threading.Event()
    real_insert = ingest._insert_original

    def insert(*args: Any) -> Recording | None:
        inserting.set()
        return real_insert(*args)

    monkeypatch.setattr(ingest, "_insert_original", insert)
    uploader = committed()
    upload = ingest.admit_upload(
        uploader,
        store,
        upload_staged,
        sha,
        size,
        "take.wav",
        collection=None,
        analyze=False,
        via=RequestedVia.ui,
    )
    upload.recording.status = upload_ends
    inserting.clear()

    def import_url() -> tuple[Recording, bool] | Conflict:
        importer = committed()
        try:
            out = ingest.admit_download(
                importer, store, download, sha, size, "take.wav", collection=None
            )
        except Conflict as exc:
            importer.rollback()
            return exc
        importer.commit()
        return out

    with ThreadPoolExecutor(1) as pool:
        result = pool.submit(import_url)
        assert inserting.wait(timeout=10)
        uploader.commit()
        got = result.result(timeout=30)
    if outcome == "duplicate":
        assert not isinstance(got, Conflict)
        rec, new = got
        assert rec.id == upload.recording.id and new is False
    else:
        assert isinstance(got, Conflict) and got.code == "not_ready"
    check = committed()
    assert (
        check.scalar(
            select(func.count()).select_from(Recording).where(Recording.source_sha256 == sha)
        )
        == 1
    )
