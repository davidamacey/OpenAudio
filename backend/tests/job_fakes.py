"""In-memory stand-ins for the jobs repository and a session, so the job lifecycle rules (cancel,
lock order, waves, ingest outcomes) run as unit tests. The real SQL is covered by `tests/db/`.

`FakeJobs.install` swaps the repository functions the lifecycle code calls; every row lock is
recorded in `locks`, in the order it was taken, and every read of children counts in `reads`.
"""

from __future__ import annotations

import itertools
import uuid
from collections import defaultdict
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from typing import Any

import pytest

from app.db.enums import TERMINAL_STATUSES, JobKind, JobStatus, RecordingStatus, RequestedVia
from app.db.models import Job, Recording
from app.repositories import jobs as jobs_repo
from app.repositories import recordings as rec_repo


class FakeJobs:
    def __init__(self) -> None:
        self.rows: dict[int, Job] = {}
        self.recordings: dict[int, Recording] = {}
        self.locks: list[int] = []
        # Every row lock, jobs and recordings, in the order taken: ("job" | "recording", id).
        self.trail: list[tuple[str, int]] = []
        self.reads = 0
        # Aggregate and bounded reads of a batch's children (`child_counts`, `unstarted_children`).
        self.counts = 0
        self.stale_rows: list[int] = []
        self._ids = itertools.count(1)

    # --- building rows -------------------------------------------------------------------------
    def put(self, job: Job) -> Job:
        if job.id is None:
            job.id = next(self._ids)
        if job.public_id is None:
            job.public_id = uuid.uuid4()
        self.rows[job.id] = job
        return job

    def new(
        self,
        kind: JobKind,
        *,
        status: JobStatus = JobStatus.queued,
        parent: Job | None = None,
        recording_id: int | None = None,
        celery_id: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> Job:
        return self.put(
            Job(
                kind=kind,
                status=status,
                params=params or {},
                result={},
                parent_job_id=parent.id if parent else None,
                recording_id=recording_id,
                celery_id=celery_id,
                requested_via=RequestedVia.ui,
                progress=0.0,
                deliveries=0,
            )
        )

    def recording(self, status: RecordingStatus, **kw: Any) -> Recording:
        rec = Recording(
            id=1000 + len(self.recordings),
            public_id=uuid.uuid4(),
            name="rec",
            status=status,
            source_sha256="ab" * 32,
            **kw,
        )
        self.recordings[rec.id] = rec
        return rec

    def kids(self, parent: Job) -> list[Job]:
        return sorted((j for j in self.rows.values() if j.parent_job_id == parent.id), key=_id)

    def leaves(self, top: Job) -> list[Job]:
        out: list[Job] = []
        for kid in self.kids(top):
            out += self.leaves(kid) if self.kids(kid) else [kid]
        return out

    # --- repository doubles --------------------------------------------------------------------
    def lock(self, _db: Any, job_id: int, *, skip_locked: bool = False) -> Job | None:
        self.locks.append(job_id)
        self.trail.append(("job", job_id))
        return self.rows.get(job_id)

    def lock_recording(self, _db: Any, recording_id: int) -> Recording | None:
        self.trail.append(("recording", recording_id))
        return self.recordings.get(recording_id)

    def by_public_id(
        self, _db: Any, public_id: uuid.UUID, *, for_update: bool = False
    ) -> Job | None:
        job = next((j for j in self.rows.values() if j.public_id == public_id), None)
        if job is not None and for_update:
            self.locks.append(job.id)
        return job

    def children(self, _db: Any, parent_id: int) -> list[Job]:
        self.reads += 1
        return sorted((j for j in self.rows.values() if j.parent_job_id == parent_id), key=_id)

    def child_counts(self, _db: Any, parent_id: int) -> jobs_repo.ChildCounts:
        self.counts += 1
        kids = [j for j in self.rows.values() if j.parent_job_id == parent_id]
        ended = [k for k in kids if k.status in TERMINAL_STATUSES]
        active = [
            k
            for k in kids
            if k.status not in TERMINAL_STATUSES
            and (k.status != JobStatus.queued or k.celery_id is not None)
        ]
        return jobs_repo.ChildCounts(
            total=len(kids),
            succeeded=sum(1 for k in kids if k.status == JobStatus.succeeded),
            ended=len(ended),
            active=len(active),
            progress=sum(k.progress for k in kids),
        )

    def unstarted_children(self, _db: Any, parent_id: int, limit: int) -> list[Job]:
        self.counts += 1
        kids = sorted((j for j in self.rows.values() if j.parent_job_id == parent_id), key=_id)
        return [k for k in kids if k.status == JobStatus.queued and k.celery_id is None][:limit]

    def first_unsuccessful_child(
        self, _db: Any, parent_id: int
    ) -> tuple[JobStatus, str | None] | None:
        kids = sorted((j for j in self.rows.values() if j.parent_job_id == parent_id), key=_id)
        bad = [k for k in kids if k.status in TERMINAL_STATUSES - {JobStatus.succeeded}]
        return (bad[0].status, bad[0].error) if bad else None

    def children_of(self, _db: Any, parent_ids: Sequence[int]) -> dict[int, list[Job]]:
        self.reads += 1
        out: dict[int, list[Job]] = defaultdict(list)
        for job in sorted(self.rows.values(), key=_id):
            if job.parent_job_id in parent_ids:
                out[job.parent_job_id].append(job)
        return out

    def lineage_ids(self, _db: Any, job_id: int) -> list[int]:
        chain: list[int] = []
        current = self.rows.get(job_id)
        while current is not None:
            chain.append(current.id)
            current = self.rows.get(current.parent_job_id) if current.parent_job_id else None
        return chain[::-1]

    def lock_subtree(self, _db: Any, job_id: int) -> list[Job]:
        below: list[Job] = []
        frontier = [job_id]
        while frontier:
            kids = [j for j in self.rows.values() if j.parent_job_id in frontier]
            below += kids
            frontier = [k.id for k in kids]
        below.sort(key=_id)
        self.locks += [j.id for j in below]
        return below

    def set_status(
        self, _db: Any, ids: Sequence[int], status: JobStatus, *, finished_at: datetime | None
    ) -> None:
        for job_id in ids:
            self.rows[job_id].status = status
            if finished_at is not None:
                self.rows[job_id].finished_at = finished_at

    def stale(self, _db: Any, **_: Any) -> list[Job]:
        """The reaper's query before the lock-order fix (it locked the rows it returned)."""
        self.locks += self.stale_rows
        return [self.rows[i] for i in self.stale_rows]

    def stale_ids(self, _db: Any, **_: Any) -> list[int]:
        return list(self.stale_rows)

    def running_tasks(self, _db: Any, kinds: Sequence[JobKind], **_: Any) -> dict[int, str]:
        return {
            j.id: j.celery_id
            for j in self.rows.values()
            if j.status == JobStatus.running and j.kind in kinds and j.celery_id is not None
        }

    def insert_many(self, _db: Any, rows: list[dict[str, Any]]) -> list[Job]:
        return [self.put(Job(**row)) for row in rows]

    def latest_for_recording(self, _db: Any, recording_id: int) -> Job | None:
        mine = [j for j in self.rows.values() if j.recording_id == recording_id]
        return max(mine, key=_id) if mine else None

    def open_ids_for_recordings(self, _db: Any, recording_ids: Sequence[int]) -> list[int]:
        rows = [
            j
            for j in self.rows.values()
            if j.recording_id in recording_ids and j.status not in TERMINAL_STATUSES
        ]
        ids = {j.id for j in rows}
        return sorted(j.id for j in rows if j.parent_job_id not in ids)

    def ingest_job_of(self, _db: Any, recording_id: int) -> Job | None:
        mine = [
            j
            for j in self.rows.values()
            if j.recording_id == recording_id and j.kind in (JobKind.ingest, JobKind.url_import)
        ]
        return max(mine, key=_id) if mine else None

    def fail_ingesting_recordings(self, _db: Any, recording_ids: Sequence[int], error: str) -> None:
        for recording_id in recording_ids:
            rec = self.recordings.get(recording_id)
            if rec is not None and rec.status == RecordingStatus.ingesting:
                rec.status, rec.error = RecordingStatus.failed, error

    def install(self, monkeypatch: pytest.MonkeyPatch) -> FakeJobs:
        for name in (
            "lock",
            "by_public_id",
            "children",
            "children_of",
            "child_counts",
            "unstarted_children",
            "first_unsuccessful_child",
            "lineage_ids",
            "lock_subtree",
            "set_status",
            "stale",
            "stale_ids",
            "running_tasks",
            "insert_many",
            "latest_for_recording",
            "ingest_job_of",
            "open_ids_for_recordings",
            "fail_ingesting_recordings",
        ):
            monkeypatch.setattr(jobs_repo, name, getattr(self, name), raising=False)
        monkeypatch.setattr(rec_repo, "lock", self.lock_recording, raising=False)
        return self

    # --- checks --------------------------------------------------------------------------------
    def assert_parents_locked_first(self) -> None:
        for i, job_id in enumerate(self.locks):
            parent = self.rows[job_id].parent_job_id
            assert parent is None or parent in self.locks[:i], (
                f"job {job_id} was locked before its parent {parent}: {self.locks}"
            )

    def open_leaves(self, top: Job) -> list[Job]:
        return [j for j in self.leaves(top) if j.status not in TERMINAL_STATUSES]


def _id(job: Job) -> int:
    return job.id


class FakeDb:
    """Enough of a Session for the lifecycle code: add/flush give ids, `info` holds the sends."""

    def __init__(self, jobs: FakeJobs) -> None:
        self.jobs = jobs
        self.info: dict[str, Any] = {}
        self.added: list[Any] = []
        self.commits = 0

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    def flush(self) -> None:
        for obj in self.added:
            if isinstance(obj, Job) and obj.id not in self.jobs.rows:
                self.jobs.put(obj)
            elif isinstance(obj, Recording) and obj.id is None:
                obj.id = 1000 + len(self.jobs.recordings)
                obj.public_id = uuid.uuid4()
                self.jobs.recordings[obj.id] = obj

    def commit(self) -> None:
        self.flush()
        self.commits += 1

    def rollback(self) -> None:
        self.info.clear()

    def get(self, model: type, key: int) -> Any:
        return self.jobs.recordings.get(key) if model is Recording else self.jobs.rows.get(key)

    def expunge(self, _obj: Any) -> None:
        return None

    @contextmanager
    def begin_nested(self) -> Iterator[None]:
        yield
        self.flush()

    def sent(self) -> list[tuple[str, str, int, str, float]]:
        from app.jobs import flow

        return list(self.info.get(flow._PENDING, []))


@contextmanager
def scope(db: FakeDb) -> Iterator[FakeDb]:
    """`session_scope` for one fake session."""
    yield db
    db.commit()


class FakeRedis:
    """The Redis calls the application makes (`app.core.redis_client`), in memory; `down` makes
    every call fail."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.hashes: dict[str, dict[str, str]] = {}
        self.down = False

    def _check(self) -> None:
        if self.down:
            from redis.exceptions import ConnectionError as RedisConnectionError

            raise RedisConnectionError("Redis is down")

    def set(self, name: str, value: str, *, nx: bool = False) -> bool | None:
        self._check()
        if nx and name in self.values:
            return None
        self.values[name] = value
        return True

    def get(self, name: str) -> str | None:
        self._check()
        return self.values.get(name)

    def mget(self, keys: Sequence[str]) -> list[str | None]:
        self._check()
        return [self.values.get(k) for k in keys]

    def hset(self, name: str, key: str, value: str) -> int:
        self._check()
        self.hashes.setdefault(name, {})[key] = value
        return 1

    def hgetall(self, name: str) -> dict[str, str]:
        self._check()
        return dict(self.hashes.get(name, {}))

    def ping(self) -> bool:
        self._check()
        return True
