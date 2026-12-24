"""Reading an engine stream that can be left at any time.

`next()` on a gRPC stream blocks until the engine sends something, and a job is cancelled by a row in the
database, so a thread reads the stream and the caller looks at its own state between messages. Leaving
cancels the call, which is how a client tells the engine to stop
(https://grpc.io/docs/guides/cancellation/); `RpcContext.cancel` has no effect on a call that has ended
(https://grpc.github.io/grpc/python/grpc.html).
"""

from __future__ import annotations

import contextlib
import queue
import threading
from collections.abc import Callable, Generator, Iterator
from typing import Final, Protocol

import grpc

from app.engine.errors import EngineBroken

TICK_S: Final = 1.0
# Messages read ahead of the caller; the rest wait in the engine (HTTP/2 flow control).
_AHEAD: Final = 64


class Stream[T](Protocol):
    def __iter__(self) -> Iterator[T]: ...
    def cancel(self) -> object: ...


class _End:
    pass


def follow[T](call: Stream[T], on_tick: Callable[[], None], tick_s: float = TICK_S) -> Generator[T]:
    """The stream's messages. `on_tick` runs before each and at least every `tick_s`; what it raises ends
    the call and reaches the caller. Close the iterator to leave early (`contextlib.closing`)."""
    box: queue.Queue[T | grpc.RpcError | _End] = queue.Queue(maxsize=_AHEAD)

    def pump() -> None:
        try:
            for message in call:
                box.put(message)
            box.put(_End())
        except grpc.RpcError as exc:
            box.put(exc)

    reader = threading.Thread(target=pump, name="engine-stream", daemon=True)
    reader.start()
    try:
        while True:
            on_tick()
            try:
                item = box.get(timeout=tick_s)
            except queue.Empty:
                # Only an error that is not gRPC's own ends the reader without a word.
                if not reader.is_alive() and box.empty():
                    raise EngineBroken("reading the engine's answer failed") from None
                continue
            if isinstance(item, _End):
                return
            if isinstance(item, grpc.RpcError):
                raise item
            yield item
    finally:
        call.cancel()
        while reader.is_alive():  # it may be waiting for room in a full queue
            with contextlib.suppress(queue.Empty):
                box.get(timeout=0.1)
