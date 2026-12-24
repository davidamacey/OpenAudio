"""What a worker does when the audio engine cannot do its work: the one place that turns a failed call into
what the job does next. For every kind of `jobs.params.ENGINE_KINDS`.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import Final

from app.engine.client import EngineClient, get_client
from app.engine.errors import EngineBroken, EngineBusy, EngineError, EngineRefused
from app.workers.context import JobBusy, JobFailed

log = logging.getLogger(__name__)

# Before another try with an engine that broke or is not there, for its restart.
BROKEN_WAIT_S: Final = 60.0
# What gRPC says when nothing answers at the engine's address, and the contract of an engine that is
# starting or stopping: no try of the job. Any other failure before the engine took it is a bug of one
# side, which the contract counts.
_NOT_THERE: Final = frozenset({"UNAVAILABLE", "DEADLINE_EXCEEDED"})


@contextmanager
def engine_client(connect: Callable[[], EngineClient] = get_client) -> Iterator[EngineClient]:
    """`with engine_client(get_client) as client`: the engine's client, and each of its failures as what
    the job does next.

    * Busy, or not there: the job waits and tries again, for at most `context.BUSY_FOR` in all.
    * Broke at its work: the same, but one of JOB_MAX_DELIVERIES. The engine may still have the job, and
      the next try finds it by its id.
    * Refused: the job fails, with a sentence for the user.
    """
    try:
        yield connect()
    except EngineBusy as exc:
        raise JobBusy(str(exc), exc.retry_after_s) from exc
    except EngineRefused as exc:
        raise JobFailed(str(exc)) from exc
    except EngineBroken as exc:
        counted = exc.accepted or exc.status not in _NOT_THERE
        raise JobBusy(str(exc), BROKEN_WAIT_S, counted=counted) from exc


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
