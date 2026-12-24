"""When a worker last took a job from each queue, kept in Redis.

The reaper fails a queued job as lost only when its queue is not being worked: a worker consumes the
queue and has taken no job from it for the whole grace. A job waiting behind hours of GPU work on a
busy queue is left alone, and so is one on a queue no worker consumes (no GPU worker on this
machine, or a solo-pool GPU worker busy with a model, which cannot answer an inspection).

One key per queue holds the time of its last claim (seconds since the epoch); the keys have no
expiry, since an old value is exactly what the reaper looks for (redis-py 8.2 `Redis.set`, whose
`nx` sets only a missing key, and `Redis.mget`, which answers the values in the order of the keys).
A missing key (the first run after an upgrade) is set to now and the grace starts there; a queue
no worker consumes has its key moved to now, so a worker that comes back gets the whole grace.
Which queues are consumed comes from Celery's `inspect(timeout=...).active_queues()` (Celery 5.7
reference, `celery.app.control.Inspect.active_queues`: {hostname: [queue info, ...]}; the reply is
None when no worker answers in time, `Inspect._prepare`).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Collection, Sequence
from datetime import timedelta

from kombu.exceptions import OperationalError as BrokerError
from redis.exceptions import RedisError

from app.core import redis_client

log = logging.getLogger(__name__)

Clock = Callable[[], float]
# How long the reaper waits for the workers to say which queues they consume.
INSPECT_TIMEOUT_S = 2.0


def _key(queue: str) -> str:
    return f"openaudio:queue:{queue}:last_claim"


def record(queue: str, *, clock: Clock = time.time) -> None:
    """Note that a worker just took a job from `queue`. A failed write is logged, not raised: the
    job runs either way, and the reaper reads nothing from a Redis it cannot reach."""
    try:
        redis_client.get_redis().set(_key(queue), repr(clock()))
    except (RedisError, OSError):
        log.warning("could not record a claim on the %s queue in Redis", queue)


def consumed_queues() -> set[str] | None:
    """The queues some worker consumes now (empty when no worker answers in time); None when the
    broker cannot be asked, so the caller can tell "no worker" from "unknown"."""
    from app.core.celery import worker_queues

    try:
        return {q for queues in worker_queues(INSPECT_TIMEOUT_S).values() for q in queues}
    except (BrokerError, RedisError, OSError, TimeoutError):
        return None


def tasks_at_work(queue: str) -> set[str] | None:
    """The tasks the workers of `queue` run now; None when they do not all say so."""
    from app.core.celery import WORKER_ANSWER_S
    from app.core.celery import tasks_at_work as ask

    try:
        return ask(queue, WORKER_ANSWER_S)
    except (BrokerError, RedisError, OSError, TimeoutError):
        return None


def idle_queues(
    queues: Sequence[str],
    grace: timedelta,
    consumed: Collection[str],
    *,
    clock: Clock = time.time,
) -> set[str] | None:
    """The queues a worker consumes that had no claim for `grace`; None when Redis cannot be read
    or written, so the caller can tell "no queue is idle" from "unknown". A queue never claimed,
    or not consumed, is not idle this run: its clock starts now."""
    now = clock()
    since = now - grace.total_seconds()
    idle: set[str] = set()
    try:
        client = redis_client.get_redis()
        raw = client.mget([_key(q) for q in queues])
        for queue, value in zip(queues, raw, strict=True):
            if queue not in consumed:
                client.set(_key(queue), repr(now))
                continue
            if value is None:
                # nx: a claim recorded since the read above is kept.
                client.set(_key(queue), repr(now), nx=True)
                continue
            try:
                last = float(value)
            except ValueError:
                client.set(_key(queue), repr(now))  # unreadable: no evidence either way
                continue
            if last < since:
                idle.add(queue)
    except (RedisError, OSError):
        return None
    return idle
