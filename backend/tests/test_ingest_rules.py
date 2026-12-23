"""Upload and ingest outcomes without a database (hardening plan, lane A items 4-6): an ingest that
ends any way but success fails its recording; one dedupe rule for the web upload and the /v1 tool;
a concurrent upload of the same file returns the winner; the staged file never outlives a request.
The same rules against PostgreSQL are in tests/db/test_ingest_db.py."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import Conflict
from app.db.enums import JobKind, JobStatus, RecordingStatus, RequestedVia
from app.db.models import Job, Recording
from app.jobs import flow
from app.repositories import recordings as rec_repo
from app.schemas.recordings import CleanRequest
from app.schemas.tool import ToolUpload
from app.services import ingest, tool, views
from app.services import jobs as jobs_service
from app.workers import context
from app.workers.handlers import ingest as ingest_handler
from tests.job_fakes import FakeDb, FakeJobs, scope

UI = RequestedVia.ui
ALL_IDLE = frozenset(flow.queues())


class Store:
    """A storage double: `put` moves the file like LocalStorage does, or fails."""

    def __init__(self, root: Path, *, fail: bool = False) -> None:
        self.root, self.fail = root, fail

    def put(self, key: str, src: Path) -> int:
        if self.fail:
            raise OSError("No space left on device")
        dest = self.root / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        src.replace(dest)
        return dest.stat().st_size

    def exists(self, key: str) -> bool:
        return (self.root / key).is_file()

    def local_path(self, key: str) -> Path:
        return self.root / key


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeJobs:
    fake = FakeJobs().install(monkeypatch)
    monkeypatch.setattr(views, "job", lambda _db, job: job)
    monkeypatch.setattr(views, "recording", lambda _db, rec: rec)
    monkeypatch.setattr(ingest, "IngestAccepted", SimpleNamespace)
    return fake


@pytest.fixture
def db(fake: FakeJobs) -> FakeDb:
    return FakeDb(fake)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return get_settings().model_copy(update={"scratch_dir": tmp_path / "scratch"})


def _session(db: FakeDb) -> Session:
    return cast(Session, db)


def _upload(db: FakeDb, settings: Settings, store: Store, data: bytes = b"RIFF audio") -> Any:
    return ingest.accept_upload(
        _session(db),
        cast(Any, store),
        settings,
        io.BytesIO(data),
        "take.wav",
        collection_id=None,
        analyze=False,
        via=UI,
    )


def _same_file(monkeypatch: pytest.MonkeyPatch, rec: Recording | None) -> None:
    monkeypatch.setattr(rec_repo, "original_by_sha", lambda _db, _sha, **_kw: rec)


def _scratch_files(settings: Settings) -> list[Path]:
    return list(settings.scratch_dir.glob("*")) if settings.scratch_dir.exists() else []


# --- (4) a failed ingest fails its recording ---------------------------------------------------


def test_a_write_error_while_ingesting_fails_the_recording(
    fake: FakeJobs,
    db: FakeDb,
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rec = fake.recording(RecordingStatus.ingesting, original_key="originals/x.wav")
    job = fake.new(JobKind.ingest, recording_id=rec.id, params={"analyze": False}, celery_id="c")

    def disk_full(*_: Any) -> float:
        raise OSError("No space left on device")

    monkeypatch.setattr(context, "session_scope", lambda: scope(db))
    monkeypatch.setattr(context, "get_settings", lambda: settings)
    monkeypatch.setattr(context, "get_storage", lambda: Store(tmp_path))
    monkeypatch.setattr(ingest_handler, "ingest_file", disk_full)
    context.execute(job.id, ingest_handler.run_ingest)
    assert job.status == JobStatus.failed
    assert rec.status == RecordingStatus.failed and "No space left" in (rec.error or "")


def test_a_reaped_ingest_fails_its_recording(fake: FakeJobs, db: FakeDb) -> None:
    rec = fake.recording(RecordingStatus.ingesting)
    job = fake.new(JobKind.ingest, recording_id=rec.id, celery_id="lost")
    job.updated_at = datetime.now(UTC) - timedelta(days=2)
    fake.stale_rows = [job.id]
    flow.reap_stale(
        _session(db),
        queued_for=timedelta(hours=1),
        running_for=timedelta(hours=1),
        idle_queues=ALL_IDLE,
    )
    assert job.status == JobStatus.failed and rec.status == RecordingStatus.failed


def test_a_reupload_of_a_failed_recording_ingests_it_again(
    fake: FakeJobs, db: FakeDb, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = fake.recording(RecordingStatus.failed, original_key="originals/x.wav")
    old = fake.new(JobKind.ingest, status=JobStatus.failed, recording_id=rec.id)
    _same_file(monkeypatch, rec)
    accepted = _upload(db, settings, Store(tmp_path))
    assert accepted.recording is rec and rec.status == RecordingStatus.ingesting
    assert accepted.job is not old and accepted.job.kind == JobKind.ingest
    assert [name for name, *_ in db.sent()] == ["openaudio.ingest"]
    assert _scratch_files(settings) == []


# --- I2: retrying a failed ingest takes the same rule as a re-upload -----------------------------


def test_retrying_a_failed_ingest_ingests_its_failed_recording_again(
    fake: FakeJobs, db: FakeDb
) -> None:
    rec = fake.recording(RecordingStatus.failed, original_key="originals/x.wav", error="crash")
    old = fake.new(JobKind.ingest, status=JobStatus.failed, recording_id=rec.id)
    retried = jobs_service.retry_job(_session(db), old.public_id)
    assert retried.kind == JobKind.ingest and retried is not old
    assert rec.status == RecordingStatus.ingesting and rec.error is None
    assert [name for name, *_ in db.sent()] == ["openaudio.ingest"]
    assert fake.trail.index(("job", old.id)) < fake.trail.index(("recording", rec.id))


@pytest.mark.parametrize("now", [RecordingStatus.ready, RecordingStatus.ingesting])
def test_retrying_an_ingest_of_a_recording_that_is_not_failed_is_refused(
    fake: FakeJobs, db: FakeDb, now: RecordingStatus
) -> None:
    """An old failed ingest of a recording since re-uploaded (ingesting) or ingested (ready): a
    retry would ingest it twice, or turn a ready recording back to ingesting."""
    rec = fake.recording(now, original_key="originals/x.wav")
    old = fake.new(JobKind.ingest, status=JobStatus.failed, recording_id=rec.id)
    with pytest.raises(Conflict) as refused:
        jobs_service.retry_job(_session(db), old.public_id)
    assert now.value in refused.value.detail
    assert rec.status == now and db.sent() == []
    assert [j.id for j in fake.rows.values()] == [old.id]


# --- (5) one dedupe rule -------------------------------------------------------------------------


def test_an_upload_of_a_file_being_ingested_returns_its_ingest_job(
    fake: FakeJobs, db: FakeDb, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = fake.recording(RecordingStatus.ingesting, original_key="originals/x.wav")
    ingesting = fake.new(JobKind.ingest, status=JobStatus.running, recording_id=rec.id)
    fake.new(JobKind.fingerprint, recording_id=rec.id)  # a newer job of another kind
    _same_file(monkeypatch, rec)
    accepted = _upload(db, settings, Store(tmp_path))
    assert accepted.job is ingesting
    assert db.sent() == [] and _scratch_files(settings) == []


def test_a_tool_upload_of_a_file_being_ingested_does_not_ingest_it_again(
    fake: FakeJobs, db: FakeDb, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = fake.recording(RecordingStatus.ingesting, original_key="originals/x.wav")
    fake.new(JobKind.ingest, status=JobStatus.running, recording_id=rec.id)
    _same_file(monkeypatch, rec)
    monkeypatch.setattr(tool, "_validate", lambda *_: (tool.OPERATIONS["clean"], CleanRequest()))
    with pytest.raises(Conflict, match="being ingested"):
        tool.submit_upload(
            _session(db),
            cast(Any, Store(tmp_path)),
            settings,
            ToolUpload(operation="clean"),
            io.BytesIO(b"RIFF audio"),
            "take.wav",
        )
    ingests = [j for j in fake.rows.values() if j.kind == JobKind.ingest]
    assert len(ingests) == 1 and _scratch_files(settings) == []


# --- (6) concurrent identical uploads and the staged file ---------------------------------------


def test_the_staged_upload_is_removed_when_storing_it_fails(
    fake: FakeJobs, db: FakeDb, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _same_file(monkeypatch, None)
    with pytest.raises(OSError, match="No space"):
        _upload(db, settings, Store(tmp_path, fail=True))
    assert _scratch_files(settings) == []


def test_the_loser_of_two_identical_uploads_gets_the_winner(
    fake: FakeJobs, db: FakeDb, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    winner = fake.recording(RecordingStatus.ingesting, original_key="originals/w.wav")
    winner_job = fake.new(JobKind.ingest, status=JobStatus.queued, recording_id=winner.id)
    looks = iter([None, winner])
    monkeypatch.setattr(rec_repo, "original_by_sha", lambda _db, _sha, **_kw: next(looks))
    violation = SimpleNamespace(
        diag=SimpleNamespace(constraint_name="uq_recordings_source_sha256_original")
    )
    real_flush = db.flush

    def flush() -> None:
        if any(isinstance(o, Recording) and o.id is None for o in db.added):
            db.added = [o for o in db.added if not isinstance(o, Recording)]
            raise IntegrityError("INSERT INTO recordings", {}, cast(Exception, violation))
        real_flush()

    monkeypatch.setattr(db, "flush", flush)
    accepted = _upload(db, settings, Store(tmp_path))
    assert accepted.recording is winner and accepted.job is winner_job
    assert db.sent() == [] and _scratch_files(settings) == []
    assert not any(isinstance(j, Job) and j.kind == JobKind.ingest for j in db.added)


# --- review items 4 and 6: one locked dedupe decision for uploads and URL imports --------------


def _violation_on_insert(db: FakeDb, monkeypatch: pytest.MonkeyPatch) -> None:
    """The next new recording hits the unique index, as when another upload committed it first."""
    violation = SimpleNamespace(
        diag=SimpleNamespace(constraint_name="uq_recordings_source_sha256_original")
    )
    real_flush = db.flush

    def flush() -> None:
        if any(isinstance(o, Recording) and o.id is None for o in db.added):
            db.added = [o for o in db.added if not isinstance(o, Recording)]
            raise IntegrityError("INSERT INTO recordings", {}, cast(Exception, violation))
        real_flush()

    monkeypatch.setattr(db, "flush", flush)


def test_a_reupload_decides_on_the_locked_row(
    fake: FakeJobs, db: FakeDb, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = fake.recording(RecordingStatus.failed, original_key="originals/x.wav")
    reads: list[dict[str, Any]] = []

    def original_by_sha(_db: Any, _sha: str, **kw: Any) -> Recording:
        reads.append(kw)
        return rec

    monkeypatch.setattr(rec_repo, "original_by_sha", original_by_sha)
    _upload(db, settings, Store(tmp_path))
    assert reads and all(kw.get("for_update") for kw in reads)


def _import(
    fake: FakeJobs,
    db: FakeDb,
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    recording_id: int | None = None,
) -> Job:
    job = fake.new(
        JobKind.url_import,
        params={"url": "https://example.org/take.wav"},
        celery_id="c",
        recording_id=recording_id,
    )

    def download(_url: str, target: Path, *_a: Any, **_k: Any) -> tuple[str, str, int]:
        target.write_bytes(b"RIFF audio")
        return "https://example.org/take.wav", "ab" * 32, 10

    monkeypatch.setattr(context, "session_scope", lambda: scope(db))
    monkeypatch.setattr(context, "get_settings", lambda: settings)
    monkeypatch.setattr(context, "get_storage", lambda: Store(tmp_path / "media"))
    monkeypatch.setattr(ingest_handler, "download", download)
    monkeypatch.setattr(ingest_handler, "ingest_file", lambda *_a: 1.0)
    monkeypatch.setattr(ingest_handler, "_queue_fingerprint", lambda *_a: None)
    context.execute(job.id, ingest_handler.run_url_import)
    return job


def test_a_url_import_that_loses_the_race_to_an_upload_ends_as_a_duplicate(
    fake: FakeJobs, db: FakeDb, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    winner = fake.recording(RecordingStatus.ready, original_key="originals/w.wav")
    looks = iter([None, winner])
    monkeypatch.setattr(rec_repo, "original_by_sha", lambda _db, _sha, **_kw: next(looks))
    _violation_on_insert(db, monkeypatch)
    job = _import(fake, db, settings, tmp_path, monkeypatch)
    assert job.status == JobStatus.succeeded, job.error
    assert job.result["duplicate"] is True and job.recording_id == winner.id


def test_a_url_import_of_a_file_still_being_ingested_is_not_called_a_duplicate(
    fake: FakeJobs, db: FakeDb, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = fake.recording(RecordingStatus.ingesting, original_key="originals/x.wav")
    _same_file(monkeypatch, rec)
    job = _import(fake, db, settings, tmp_path, monkeypatch)
    assert job.status == JobStatus.failed and "still being ingested" in (job.error or "")
    assert "Already in the library" not in (job.summary or "")
    assert job.recording_id is None and rec.status == RecordingStatus.ingesting


def test_a_redelivered_url_import_resumes_its_own_recording(
    fake: FakeJobs, db: FakeDb, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The worker died after the import made its recording (acks_late redelivers the task): the
    recording it finds `ingesting` is its own, so it ingests it, instead of failing it as a copy
    still being ingested."""
    rec = fake.recording(RecordingStatus.ingesting, original_key="originals/x.wav")
    _same_file(monkeypatch, rec)
    job = _import(fake, db, settings, tmp_path, monkeypatch, recording_id=rec.id)
    assert job.status == JobStatus.succeeded, job.error
    assert job.result == {"recording_id": str(rec.public_id), "duration_s": 1.0}
    assert job.deliveries == 1 and rec.status == RecordingStatus.ingesting


def test_a_redelivered_url_import_does_not_take_over_another_ingest(
    fake: FakeJobs, db: FakeDb, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The import found a copy on its first delivery, and a re-upload is ingesting that copy now:
    the recording is not the import's to ingest, so it is still refused as not ready."""
    rec = fake.recording(RecordingStatus.ingesting, original_key="originals/x.wav")
    _same_file(monkeypatch, rec)
    real_new = fake.new

    def new_then_reupload(kind: JobKind, **kw: Any) -> Job:
        job = real_new(kind, **kw)
        real_new(JobKind.ingest, status=JobStatus.running, recording_id=rec.id)
        return job

    monkeypatch.setattr(fake, "new", new_then_reupload)
    job = _import(fake, db, settings, tmp_path, monkeypatch, recording_id=rec.id)
    assert job.status == JobStatus.failed and "still being ingested" in (job.error or "")
    assert rec.status == RecordingStatus.ingesting
