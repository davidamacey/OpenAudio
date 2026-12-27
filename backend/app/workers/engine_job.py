"""What a worker does when the audio engine cannot do its work: the one place that turns a failed call into
what the job does next. For every kind of `jobs.params.ENGINE_KINDS`.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Final

from app.engine._gen import engine_pb2 as pb
from app.engine.client import get_client
from app.engine.errors import EngineBroken, EngineBusy, EngineError, EngineRefused
from app.jobs import flow
from app.jobs.params import validate
from app.workers.context import JobBusy, JobContext, JobFailed

log = logging.getLogger(__name__)

# Before another try with an engine that broke or is not there, for its restart.
BROKEN_WAIT_S: Final = 60.0
# What gRPC says when nothing answers at the engine's address, and the contract of an engine that is
# starting or stopping: no try of the job. Any other failure before the engine took it is a bug of one
# side, which the contract counts.
_NOT_THERE: Final = frozenset({"UNAVAILABLE", "DEADLINE_EXCEEDED"})
_NOT_UP: Final = frozenset({"NOT_READY", "DRAINING"})
# The one bound on waiting for an engine that is not there: as long as `openaudio.sh start` gives every
# service to become healthy, so an engine that is only starting is not given up. The much longer
# `context.BUSY_FOR` is for an engine that answers and is full of other work, where one job may take
# DEADLINE_S.
UNREACHABLE_FOR: Final = timedelta(minutes=15)
# The engine ends its work by the deadline, with what is done; this side waits a little longer for that
# answer. Both end before the reaper takes the job for lost (`tasks.reap_stale_jobs`).
DEADLINE_S: Final = 5 * 3600
ANSWER_S: Final = 300
# What a job that the engine has taken waits for there, for the page (`Progress.waiting`).
_ROOM_WAIT: Final[dict[int, str]] = {
    pb.ROOM_WAIT_LIVE_SESSION: "a live session has its card",
    pb.ROOM_WAIT_OTHER_WORK: "other work has its card",
    pb.ROOM_WAIT_PLACE: "other jobs come first",
}


class EngineUnreachable(JobFailed):
    """The engine was not there for UNREACHABLE_FOR."""


@contextmanager
def engine_client[C](ctx: JobContext, connect: Callable[[], C]) -> Iterator[C]:
    """`with engine_client(ctx, get_client) as client`: what `connect` gives, and each failure of the engine,
    there and in the block, as what the job does next.

    * Busy: the job waits and tries again, for at most `context.BUSY_FOR` in all.
    * Not there, starting or stopping: the same, for at most UNREACHABLE_FOR at a stretch; then
      `EngineUnreachable`.
    * Broke at its work: the same, but one of JOB_MAX_DELIVERIES. The engine may still have the job, and
      the next try finds it by its id.
    * Refused: the job fails, with a sentence for the user.
    """
    try:
        yield connect()
    except EngineBusy as exc:
        _note_wait(ctx, exc, away=exc.reason in _NOT_UP)
        raise JobBusy(str(exc), exc.retry_after_s) from exc
    except EngineRefused as exc:
        raise JobFailed(str(exc)) from exc
    except EngineBroken as exc:
        counted = exc.accepted or exc.status not in _NOT_THERE
        _note_wait(ctx, exc, away=not counted)
        raise JobBusy(str(exc), BROKEN_WAIT_S, counted=counted) from exc


def _note_wait(ctx: JobContext, exc: EngineError, *, away: bool) -> None:
    """Keep with the job what it waits for, for the page, and since when the engine is not there. Raises
    when that is too long."""
    with ctx.session() as db:
        job = ctx.lock_running(db)
        since = flow.now() if away else None
        if away and (first := job.params.get("unreachable_since")):
            since = datetime.fromisoformat(first)
        if since is not None and flow.now() - since >= UNREACHABLE_FOR:
            minutes = UNREACHABLE_FOR.total_seconds() / 60
            raise EngineUnreachable(f"Gave up after {minutes:.0f} minutes: {exc}") from exc
        waits = {"unreachable_since": since and since.isoformat(), "waiting_for": str(exc)}
        job.params = validate(job.kind, {**job.params, **waits})


def wait_is_over(ctx: JobContext) -> None:
    """The engine has the job. A later wait, also one after this worker stops or dies, starts anew."""
    with ctx.session() as db:
        job = ctx.lock_running(db)
        none = dict.fromkeys(("first_try_at", "unreachable_since", "waiting_for"))
        job.params = validate(job.kind, {**job.params, **none})


class EngineWait:
    """Keeps with a job what it waits for inside the engine, which bounds that wait itself."""

    def __init__(self, ctx: JobContext) -> None:
        self._ctx = ctx
        self._told: int = pb.ROOM_WAIT_UNSPECIFIED

    def at(self, progress: pb.Progress) -> None:
        """Written when it changes: the engine says it with every event."""
        if progress.waiting == self._told:
            return
        self._told = progress.waiting
        waits = self._told != pb.ROOM_WAIT_UNSPECIFIED
        why = _ROOM_WAIT.get(self._told, "it has not begun") if waits else None
        with self._ctx.session() as db:
            job = self._ctx.lock_running(db)
            job.params = validate(job.kind, {**job.params, "waiting_for": why})


def collect_result(job_id: str) -> None:
    """Tell the engine that the result of this job is stored. One that does not hear it drops the result by
    itself after some hours, so nothing here fails for it. A job that ends without success is cancelled in
    the engine, which ends the hold too."""
    try:
        get_client().collect(job_id)
    except EngineError as exc:
        log.warning("engine job %s was not collected: %s", job_id, exc)


def cancel_jobs(job_ids: Sequence[str]) -> list[str]:
    """Stop these jobs in the engine; answers those to try again, when it cannot be reached."""
    for i, job_id in enumerate(job_ids):
        try:
            get_client().cancel(job_id)
        except EngineRefused as exc:
            log.warning("engine job %s was not cancelled: %s", job_id, exc)
        except EngineError as exc:
            log.warning("the engine cannot be asked to cancel %d jobs: %s", len(job_ids) - i, exc)
            return list(job_ids[i:])
    return []
