"""Waiting for another process's answer from an async route without holding a thread for the wait."""

from __future__ import annotations

import time
from collections.abc import Callable

import anyio


async def poll_until[T](
    check: Callable[[], T | None], *, timeout_s: float, interval_s: float
) -> T | None:
    """`check` (a short blocking call, run in a thread) every `interval_s` until it answers, or None
    once `timeout_s` has passed. The sleep between is `anyio.sleep`, so a waiting request takes no
    token from the thread pool (https://anyio.readthedocs.io/en/stable/threads.html)."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        await anyio.sleep(interval_s)
        found = await anyio.to_thread.run_sync(check)
        if found is not None:
            return found
    return None
