"""A search waiting for the query worker holds no thread, so a worker that is down cannot fill the
API's thread pool and stall every other route."""

from __future__ import annotations

import time
from collections.abc import Callable, Coroutine
from types import SimpleNamespace
from typing import Any, cast

import anyio
import pytest
from celery.exceptions import TimeoutError as CeleryTimeout
from sqlalchemy.orm import Session

from app.api.routes import tool as tool_routes
from app.api.routes import understanding as understanding_routes
from app.core.celery import celery_app
from app.core.config import Settings, get_settings
from app.core.errors import Unavailable
from app.services import search

THREADS, SEARCHES, TIMEOUT_S = 2, 8, 1.0


class Unanswered:
    """An AsyncResult no worker answers: `get` blocks its thread, as Celery's does."""

    backend = SimpleNamespace(remove_pending_result=lambda _result: None)

    def ready(self) -> bool:
        return False

    def get(self, timeout: float) -> Any:
        time.sleep(timeout)
        raise CeleryTimeout

    def forget(self) -> None:
        pass


def _settings(**update: Any) -> Settings:
    return get_settings().model_copy(update={"search_timeout_s": TIMEOUT_S, **update})


def _ui_search(settings: Settings) -> Coroutine[Any, Any, Any]:
    return understanding_routes.search_audio(cast(Session, None), settings, "a dog", None, 20)


def _tool_search(settings: Settings) -> Coroutine[Any, Any, Any]:
    return tool_routes.search_audio(cast(Session, None), settings, "a dog", 10)


@pytest.mark.parametrize("route", [_ui_search, _tool_search], ids=["api", "v1"])
def test_waiting_searches_leave_the_thread_pool_free(
    monkeypatch: pytest.MonkeyPatch, route: Callable[[Settings], Coroutine[Any, Any, Any]]
) -> None:
    monkeypatch.setattr(celery_app, "send_task", lambda *_a, **_kw: Unanswered())
    codes: list[str] = []
    other_routes_waited: list[float] = []

    async def one() -> None:
        try:
            await route(_settings())
        except Unavailable as exc:
            codes.append(exc.code)

    async def main() -> None:
        anyio.to_thread.current_default_thread_limiter().total_tokens = THREADS
        async with anyio.create_task_group() as tg:
            for _ in range(SEARCHES):
                tg.start_soon(one)
            await anyio.sleep(0.2)
            started = time.monotonic()
            await anyio.to_thread.run_sync(lambda: None)  # what any sync route needs
            other_routes_waited.append(time.monotonic() - started)

    started = time.monotonic()
    anyio.run(main)
    assert other_routes_waited[0] < 0.3
    assert codes == ["query_unavailable"] * SEARCHES
    assert time.monotonic() - started < 2 * TIMEOUT_S  # all waited at once, not in turn


class PubSub:
    def __init__(self) -> None:
        self.channels: set[bytes] = set()

    def subscribe(self, key: bytes) -> None:
        self.channels.add(key)

    def unsubscribe(self, key: bytes) -> None:
        self.channels.discard(key)


class ResultStore:
    """The Redis calls Celery's result backend makes: the result shows up after a few looks."""

    def __init__(self, status: str, result: Any) -> None:
        self.meta = {"status": status, "result": result, "task_id": "t1", "traceback": None}
        self.listener = PubSub()
        self.looks = 0
        self.deleted = False
        self.listening_at_first_look: set[bytes] | None = None

    def pubsub(self, **_kw: Any) -> PubSub:
        return self.listener

    def get(self, _key: bytes) -> str | None:
        if self.listening_at_first_look is None:
            self.listening_at_first_look = set(self.listener.channels)
        self.looks += 1
        return str(celery_app.backend.encode(self.meta)) if self.looks > 2 else None

    def delete(self, _key: bytes) -> None:
        self.deleted = True


def _answering(monkeypatch: pytest.MonkeyPatch, store: ResultStore) -> None:
    """`send_task` as Celery does it with the Redis backend (subscribe, then the AsyncResult)."""

    def send_task(*_a: Any, **_kw: Any) -> Any:
        backend = celery_app.backend  # this thread's
        monkeypatch.setattr(backend, "client", store)
        backend.on_task_call(None, "t1")
        return celery_app.AsyncResult("t1")

    monkeypatch.setattr(celery_app, "send_task", send_task)


def test_the_vector_is_returned_once_the_worker_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    store = ResultStore("SUCCESS", [0.25, 1])
    _answering(monkeypatch, store)
    assert anyio.run(search.embed_query, _settings(), "a dog") == [0.25, 1.0]
    assert store.deleted
    # The answer is polled, so nothing stays subscribed for a vector nobody would read.
    assert store.listening_at_first_look == set()


def test_the_workers_own_error_is_shown(monkeypatch: pytest.MonkeyPatch) -> None:
    error = {"exc_type": "RuntimeError", "exc_message": ["no weights"], "exc_module": "builtins"}
    store = ResultStore("FAILURE", error)
    _answering(monkeypatch, store)
    with pytest.raises(Unavailable, match="the search model failed: no weights"):
        anyio.run(search.embed_query, _settings(), "a dog")
    assert store.deleted


def test_a_query_nobody_waits_for_any_more_is_never_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """The query worker takes one query at a time; one whose search has already given up must not
    hold up the queries behind it (Celery skips a task not started before `expires`)."""
    sent: list[dict[str, Any]] = []

    def send_task(*_a: Any, **kw: Any) -> Unanswered:
        sent.append(kw)
        return Unanswered()

    monkeypatch.setattr(celery_app, "send_task", send_task)
    with pytest.raises(Unavailable):
        anyio.run(search.embed_query, _settings(search_timeout_s=0.2), "a dog")
    assert [kw.get("expires") for kw in sent] == [0.2]
