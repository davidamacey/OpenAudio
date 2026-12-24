"""A job result that was too large for one message comes in numbered parts; this puts it together."""

from __future__ import annotations

from typing import Final

from google.protobuf.message import DecodeError

from app.engine._gen import engine_pb2 as pb
from app.engine.errors import EngineBroken

# Bounds the memory one job may take here; the largest score table the engine returns is 16 MiB.
MAX_RESULT_BYTES: Final = 64 * 1024 * 1024


class ResultParts:
    def __init__(self, method: str, max_bytes: int = MAX_RESULT_BYTES) -> None:
        self._method = method
        self._max_bytes = max_bytes
        self._parts: list[bytes] = []
        self._size = 0

    def add(self, chunk: pb.ResultChunk) -> pb.JobResult | None:
        """The whole result once its last part is here. Never a partial one: a gap is an error."""
        self._size += len(chunk.data)
        if chunk.seq != len(self._parts) or self._size > self._max_bytes:
            raise EngineBroken(
                "the engine's result came incomplete or too large", method=self._method
            )
        self._parts.append(chunk.data)
        if not chunk.last:
            return None
        try:
            return pb.JobResult.FromString(b"".join(self._parts))
        except DecodeError:
            raise EngineBroken("the engine's result cannot be read", method=self._method) from None
