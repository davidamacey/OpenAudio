"""When a worker last took a job from each queue, kept in Redis.

The reaper fails a queued job as lost only when its queue is not being worked: no claim from that
queue for the whole grace. A job waiting behind hours of GPU work on a busy queue is left alone.
One key per queue holds the time of its last claim (seconds since the epoch); the keys have no
expiry, since an old value is exactly what the reaper looks for (redis-py 8.2 `Redis.set` and
`Redis.mget`, which answers the values in the order of the keys).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from datetime import timedelta
from functools import lru_cache
from typing import Any

from redis.exceptions import RedisError

from app.core.config import get_settings

log = logging.getLogger(__name__)

TIMEOUT_S = 2
Clock = Callable[[], float]


def _key(queue: str) -> str:
    return f"openaudio:queue:{queue}:last_claim"


@lru_cache
def _client() -> Any:
    """One client per process; redis-py keeps a connection pool behind it."""
    import redis

    return redis.Redis.from_url(
        get_settings().redis_url, socket_timeout=TIMEOUT_S, socket_connect_timeout=TIMEOUT_S
    )


def record(queue: str, *, clock: Clock = time.time) -> None:
    """Note that a worker just took a job from `queue`. A failed write is logged, not raised: the
    job runs either way, and the reaper reads nothing from a Redis it cannot reach."""
    try:
        _client().set(_key(queue), repr(clock()))
    except (RedisError, OSError):
        log.warning("could not record a claim on the %s queue in Redis", queue)


def idle_queues(
    queues: Sequence[str], grace: timedelta, *, clock: Clock = time.time
) -> set[str] | None:
    """The queues with no claim for `grace` (or never claimed); None when Redis cannot be read,
    so the caller can tell "no queue is idle" from "unknown"."""
    try:
        raw = _client().mget([_key(q) for q in queues])
    except (RedisError, OSError):
        return None
    since = clock() - grace.total_seconds()
    idle: set[str] = set()
    for queue, value in zip(queues, raw, strict=True):
        try:
            last = float(value) if value is not None else None
        except ValueError:
            last = None  # an unreadable value is no evidence of a claim
        if last is None or last < since:
            idle.add(queue)
    return idle
