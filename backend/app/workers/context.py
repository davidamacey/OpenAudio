"""What a job handler gets: its parameters, its recording, a private scratch folder, and short
database sessions for progress, outputs and child recordings. No session stays open while a model
runs (BE M6); every task has its own temporary directory (BE M5)."""

from __future__ import annotations

import logging
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from celery.exceptions import Reject
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.celery import worker_stopping
from app.core.config import Settings, get_settings
from app.core.hashing import sha256_file
from app.db.enums import (
    TERMINAL_STATUSES,
    Derivation,
    JobKind,
    JobStatus,
    Origin,
    OutputKind,
    RecordingStatus,
)
from app.db.models import Job, JobOutput, Recording
from app.db.session import session_scope
from app.engine.leave import KeepsRunning
from app.jobs import claims, flow
from app.jobs.params import ENGINE_KINDS, validate
from app.ml import catalog
from app.repositories import jobs as jobs_repo
from app.repositories import recordings as rec_repo
from app.sound import audio as media_audio
from app.sound.peaks import write_peaks
from app.storage import base as keys
from app.storage.local import LocalStorage, get_storage

log = logging.getLogger(__name__)
PROGRESS_EVERY_S = 1.0
# How long a job waits for a busy engine in all, and the longest it waits between two tries.
BUSY_FOR = timedelta(hours=6)
BUSY_WAIT_MAX_S = 300.0


class JobCancelled(Exception):
    """Raised inside a handler when the job was cancelled; the job ends `cancelled`."""


class JobFailed(Exception):
    """A handled failure whose message is shown to the user as the job error."""


class JobLost(KeepsRunning):
    """The job is no longer this worker's: it was deleted, it ended, or another try has it. Nothing more
    is written, not even its end, and the engine is not told to stop: that try may be waiting for the same
    job there. Whoever ended or deleted the job has told it (`flow.finish`)."""


class WorkerStopping(KeepsRunning):
    """This worker was told to stop while the job waited for the engine. The engine goes on with a job of its
    own (`jobs.params.ENGINE_JOB_KINDS`), and the next worker finds it there by its id; a call ends with
    this side, and the next worker makes it again."""


class JobBusy(Exception):
    """The audio engine cannot take the job now: it goes back to its queue and runs again after
    `retry_after_s`, for at most BUSY_FOR. Only for ENGINE_KINDS; `engine_job.engine_client` raises it.
    `counted`: this try was one of JOB_MAX_DELIVERIES, after which the job fails with this message; the
    engine broke at its work, which this job may cause."""

    def __init__(self, message: str, retry_after_s: float, *, counted: bool = False) -> None:
        super().__init__(message)
        self.retry_after_s = retry_after_s
        self.counted = counted


@dataclass(frozen=True)
class RecordingRef:
    id: int
    public_id: UUID
    name: str
    parent_id: int | None
    derivation: Derivation
    canonical_key: str | None
    original_key: str | None
    duration_s: float | None
    sample_rate: int | None
    channels: int | None
    status: RecordingStatus

    @classmethod
    def of(cls, rec: Recording) -> RecordingRef:
        return cls(
            id=rec.id,
            public_id=rec.public_id,
            name=rec.name,
            parent_id=rec.parent_id,
            derivation=rec.derivation,
            canonical_key=rec.canonical_key,
            original_key=rec.original_key,
            duration_s=rec.duration_s,
            sample_rate=rec.sample_rate,
            channels=rec.channels,
            status=rec.status,
        )

    def file_key(self) -> str:
        """The file the engine reads: the original, or the only one of a recording made here."""
        key = self.original_key or self.canonical_key
        if key is None:
            raise JobFailed(f"recording {self.name!r} has no audio file")
        return key


@dataclass(frozen=True)
class NewChild:
    """Produced audio that is to be a recording; its files are still in the job's folder."""

    public_id: UUID
    name: str
    derivation: Derivation
    flac: Path
    peaks: Path
    sha256: str
    size_bytes: int
    sample_rate: int
    channels: int
    duration_s: float


@dataclass
class JobContext:
    job_id: int
    public_id: UUID
    kind: JobKind
    params: dict[str, Any]
    recording: RecordingRef | None
    collection_id: int | None
    scratch: Path
    settings: Settings
    store: LocalStorage
    summary: str | None = None
    result: dict[str, Any] = field(default_factory=dict)
    _last_progress: float = 0.0

    @contextmanager
    def session(self) -> Iterator[Session]:
        with session_scope() as db:
            yield db

    def require_recording(self) -> RecordingRef:
        if self.recording is None:
            raise JobFailed("this job has no recording")
        return self.recording

    def canonical_path(self, recording: RecordingRef | None = None) -> Path:
        rec = recording or self.require_recording()
        if rec.canonical_key is None or rec.status != RecordingStatus.ready:
            raise JobFailed(f"recording {rec.name!r} is not ready (still ingesting or failed)")
        return self.store.local_path(rec.canonical_key)

    def progress(self, fraction: float, *, force: bool = False) -> None:
        """Record progress at most once a second. Raises when the job is not running any more
        (`lock_running`), which ends the handler: a threads pool has no time limit of its own, so the
        row is what stops a handler there. So does the end of the worker (`WorkerStopping`), except for
        `force`: then the engine has answered and the results are about to be written."""
        if not force and self.kind in ENGINE_KINDS and worker_stopping():
            raise WorkerStopping("the worker stops")
        now = time.monotonic()
        if not force and now - self._last_progress < PROGRESS_EVERY_S:
            return
        self._last_progress = now
        with self.session() as db:
            job = self.lock_running(db)
            job.progress = max(0.0, min(0.99, fraction))

    def lock_running(self, db: Session) -> Job:
        """The job's row, locked: first in the transaction that writes its results, so nothing is written
        for a job that was cancelled, reaped or deleted meanwhile, and two tries write one after the
        other. Raises when it is not running."""
        job = jobs_repo.lock(db, self.job_id)
        if job is not None and job.status == JobStatus.cancelling:
            raise JobCancelled("cancelled")
        if job is None or job.status != JobStatus.running:
            raise JobLost("the job was deleted, has ended or waits for another try")
        return job

    def add_output(
        self,
        path: Path,
        *,
        name: str,
        kind: OutputKind,
        fmt: str,
        media_type: str,
    ) -> UUID:
        """Store a file as an output of this job (`outputs/<output id>.<ext>`)."""
        with self.session() as db:
            out = JobOutput(
                job_id=self.job_id, kind=kind, name=name, format=fmt, media_type=media_type
            )
            db.add(out)
            db.flush()
            key = keys.output_key(out.public_id, fmt)
            out.size_bytes = self.store.put(key, path)
            out.storage_key = key
            return out.public_id

    def new_child(self, flac: Path, *, name: str, derivation: Derivation) -> NewChild:
        """Read what is stored of produced audio. Whole files are read: no session is open meanwhile."""
        public_id = uuid4()
        peaks = self.scratch / f"peaks-{public_id}.json"
        write_peaks(flac, peaks)
        sample_rate, channels, frames = media_audio.info(flac)
        return NewChild(
            public_id=public_id,
            name=name,
            derivation=derivation,
            flac=flac,
            peaks=peaks,
            sha256=sha256_file(flac),
            size_bytes=flac.stat().st_size,
            sample_rate=sample_rate,
            channels=channels,
            duration_s=frames / sample_rate,
        )

    def add_child_recording(
        self, db: Session, child: NewChild, *, derived_by_run_id: int | None = None
    ) -> RecordingRef:
        """Register produced audio as a new recording under the job's own (BE H1), ready to analyse and in
        its collections, and list it as an audio output of the job. In the caller's transaction, which
        has locked the job: a recording is deleted after its jobs, so it is still there. The files are in
        the store already (`storing.store_child`)."""
        parent = self.require_recording()
        row = Recording(
            public_id=child.public_id,
            parent_id=parent.id,
            derivation=child.derivation,
            derived_by_run_id=derived_by_run_id,
            name=child.name,
            origin=Origin.derived,
            source_sha256=child.sha256,
            canonical_key=keys.canonical_key(child.public_id),
            peaks_key=keys.peaks_key(child.public_id),
            container="flac",
            codec="flac",
            duration_s=child.duration_s,
            sample_rate=child.sample_rate,
            channels=child.channels,
            size_bytes=child.size_bytes,
            status=RecordingStatus.ready,
        )
        db.add(row)
        db.flush()
        rec_repo.copy_collections(db, parent.id, row.id)
        db.add(
            JobOutput(
                job_id=self.job_id,
                kind=OutputKind.audio,
                name=f"{child.name}.flac",
                format="flac",
                media_type="audio/flac",
                storage_key=row.canonical_key,
                size_bytes=row.size_bytes,
                recording_id=row.id,
            )
        )
        db.flush()
        return RecordingRef.of(row)


Handler = Callable[[JobContext], None]


def _claim(
    job_id: int, settings: Settings, task_id: str | None = None
) -> tuple[Job, RecordingRef | None] | None:
    """Take the job (`_take`), then note that its queue is being worked (`claims`), after the
    transaction so no row lock is held while Redis answers."""
    kind, claimed = _take(job_id, settings, task_id)
    if kind is not None:
        claims.record(flow.queue_of(kind))
    return claimed


def _take(
    job_id: int, settings: Settings, task_id: str | None
) -> tuple[JobKind | None, tuple[Job, RecordingRef | None] | None]:
    """Mark the job running, counting deliveries (poison files fail after JOB_MAX_DELIVERIES).
    Its parents are locked first: ending the job here also updates them. Answers the job's kind
    (None when the row is gone) and the job to run, if any.

    A job that is running is taken again only by the message it runs under: the broker delivers that one
    a second time when its worker died. Another message for it (a wait that was sent, and the one before
    it delivered again) finds a worker at work and is dropped."""
    with session_scope() as db:
        job = flow.lock_lineage(db, job_id)
        if job is None:
            return None, None
        kind = job.kind
        if job.status in TERMINAL_STATUSES:
            return kind, None
        if task_id is not None:
            held = job.status in (JobStatus.running, JobStatus.cancelling)
            if held and job.celery_id not in (None, task_id):
                log.warning("job %s runs under another task; this one is dropped", job.public_id)
                return kind, None
            job.celery_id = task_id
        if job.status == JobStatus.cancelling:
            flow.finish(db, job, JobStatus.cancelled)
            return kind, None
        job.deliveries += 1
        if job.deliveries > settings.job_max_deliveries:
            flow.finish(
                db,
                job,
                JobStatus.failed,
                error=(
                    f"the worker stopped {job.deliveries - 1} times on this job (out of memory or "
                    "a crash on this file); not retrying"
                ),
            )
            return kind, None
        job.status = JobStatus.running
        job.started_at = flow.now()
        rec = db.get(Recording, job.recording_id) if job.recording_id else None
        db.flush()
        db.expunge(job)
        return kind, (job, RecordingRef.of(rec) if rec else None)


def _end(job_id: int, status: JobStatus, **fields: Any) -> None:
    with session_scope() as db:
        job = flow.lock_lineage(db, job_id)
        if job is None or job.status in TERMINAL_STATUSES:
            return
        flow.finish(db, job, status, **fields)


def _wait_or_end(job_id: int, busy: JobBusy) -> None:
    """Queue the job again, unless it was cancelled meanwhile, has waited long enough or broke the
    engine too often."""
    with session_scope() as db:
        job = flow.lock_lineage(db, job_id)
        if job is None or job.status in TERMINAL_STATUSES:
            return
        if job.status == JobStatus.cancelling:
            flow.finish(db, job, JobStatus.cancelled)
            return
        if job.kind not in ENGINE_KINDS:
            # Its params have no `first_try_at`: it would wait for ever, or stay `running`.
            flow.finish(db, job, JobStatus.failed, error=f"{busy}; try again later")
            return
        if busy.counted and job.deliveries >= get_settings().job_max_deliveries:
            flow.finish(db, job, JobStatus.failed, error=str(busy))
            return
        first = job.params.get("first_try_at")
        # An engine that had taken the job ended the wait before it.
        since = datetime.fromisoformat(first) if first and not busy.counted else flow.now()
        if flow.now() - since >= BUSY_FOR:
            hours = BUSY_FOR.total_seconds() / 3600
            flow.finish(db, job, JobStatus.failed, error=f"gave up after {hours:.0f} hours: {busy}")
            return
        job.params = validate(job.kind, {**job.params, "first_try_at": since.isoformat()})
        if not busy.counted:
            job.deliveries -= 1
        delay_s = min(BUSY_WAIT_MAX_S, max(1.0, busy.retry_after_s))
        flow.wait_and_retry(db, job, delay_s)


def _hand_back(job_id: int, task_id: str | None) -> bool:
    """Queue the job again under the message it runs under, which the caller gives back to the broker. That
    is no failed try. False when there is nothing to give back: the job was cancelled, ended or taken."""
    with session_scope() as db:
        job = flow.lock_lineage(db, job_id)
        if job is None or job.status in TERMINAL_STATUSES:
            return False
        if task_id is not None and job.celery_id != task_id:
            return False
        if job.status == JobStatus.cancelling:
            flow.finish(db, job, JobStatus.cancelled)
            return False
        job.status = JobStatus.queued
        job.started_at = None
        job.deliveries -= 1
        # Also says that the engine may have the job, for a cancel before the next try.
        job.params = validate(job.kind, {**job.params, "first_try_at": flow.now().isoformat()})
        return True


def run_freeing_memory(handler: Callable[[Any], None], ctx: Any, free: Callable[[], None]) -> None:
    """Run the step; on a memory shortage (another app shares the card, or idle models are still
    loaded) unload them and run it once more."""
    try:
        handler(ctx)
    except Exception as exc:  # torch, pyannote and our own wrapper each raise their own type
        if not (isinstance(exc, MemoryError) or "out of memory" in str(exc).lower()):
            raise
        log.warning("out of memory, unloading idle models and retrying: %s", exc)
        free()
        handler(ctx)


def execute(job_id: int, handler: Handler, task_id: str | None = None) -> None:
    """Run a job to its end. `task_id`: the message that asks for it (`_take`). When the worker is told to
    stop meanwhile, the message goes back to its queue (`Reject`, for a task with `acks_late`):
    https://docs.celeryq.dev/en/v5.7.0/userguide/tasks.html#reject"""
    settings = get_settings()
    claimed = _claim(job_id, settings, task_id)
    if claimed is None:
        return
    job, recording = claimed
    settings.scratch_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        dir=settings.scratch_dir, prefix=f"job-{job.public_id}-"
    ) as tmp:
        ctx = JobContext(
            job_id=job.id,
            public_id=job.public_id,
            kind=job.kind,
            params=job.params,
            recording=recording,
            collection_id=job.collection_id,
            scratch=Path(tmp),
            settings=settings,
            store=get_storage(),
        )
        try:
            run_freeing_memory(handler, ctx, catalog.registry().unload_all)
        except JobCancelled:
            _end(job_id, JobStatus.cancelled, summary=ctx.summary)
        except JobLost as exc:
            log.info("job %s: %s", job.public_id, exc)
        except WorkerStopping as exc:
            try:
                again = _hand_back(job_id, task_id)
            except SQLAlchemyError:
                # The row still says `running` under this message, which may take it again.
                log.exception("job %s goes back to the broker only", job.public_id)
                again = True
            if again:
                log.info("job %s: %s; the next one takes it over", job.public_id, exc)
                raise Reject(str(exc), requeue=True) from exc
        except JobBusy as exc:
            log.info("job %s waits for the engine: %s", job.public_id, exc)
            _wait_or_end(job_id, exc)
        except JobFailed as exc:
            _end(job_id, JobStatus.failed, error=str(exc), summary=ctx.summary)
        except Exception as exc:  # any failure must end the job, with its message
            log.exception("job %s (%s) failed", job.public_id, job.kind.value)
            _end(job_id, JobStatus.failed, error=f"{type(exc).__name__}: {exc}")
        else:
            _end(job_id, JobStatus.succeeded, summary=ctx.summary, result=ctx.result)
