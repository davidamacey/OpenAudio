"""The one Redis client of a process (queue claims, model state, GPU memory, the readiness check).

A client built from a URL passes its arguments to the ConnectionPool behind it (redis-py 8.2
"Connecting to Redis": URL arguments go to the pool's initializer), so one client per URL is shared
and its callers never close it: closing one disconnects connections others are using. Every call is
bounded: a Redis that does not answer fails in TIMEOUT_S, not when the OS gives up.
"""

from __future__ import annotations

from functools import lru_cache

import redis

from app.core.config import get_settings

TIMEOUT_S = 2.0


def get_redis(url: str | None = None) -> redis.Redis:
    """The shared client for `url` (default: the configured Redis)."""
    return _client(url or get_settings().redis_url)


@lru_cache
def _client(url: str) -> redis.Redis:
    return redis.Redis.from_url(url, socket_timeout=TIMEOUT_S, socket_connect_timeout=TIMEOUT_S)


def forget() -> None:
    """Drop the cached clients (tests, or after the settings change)."""
    _client.cache_clear()
