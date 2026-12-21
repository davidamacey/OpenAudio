"""Worker inspection must not run concurrently: a broadcast holds one broker connection and takes a
second to publish, so enough of them at once empty the pool and none ever returns."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

import pytest

from app.core.celery import celery_app
from app.services import system


def test_requests_at_once_share_one_inspection(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    running, most = 0, 0
    guard = Lock()

    class Inspect:
        def _answer(self, name: str) -> dict[str, list[dict[str, str]]]:
            nonlocal running, most
            with guard:
                calls.append(name)
                running += 1
                most = max(most, running)
            time.sleep(0.02)
            with guard:
                running -= 1
            return {"cpu@a": [{"name": "cpu"}]}

        def active_queues(self) -> dict[str, list[dict[str, str]]]:
            return self._answer("queues")

        def active(self) -> dict[str, list[dict[str, str]]]:
            return self._answer("active")

    monkeypatch.setattr(celery_app.control, "inspect", lambda **_: Inspect())
    system.forget_workers()
    with ThreadPoolExecutor(max_workers=20) as pool:
        answers = list(pool.map(lambda _: system.workers(), range(20)))
    assert most == 1
    assert calls == ["queues", "active"]
    assert all([w.name for w in found] == ["cpu@a"] for found in answers)
