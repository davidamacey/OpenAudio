"""Where the engine is and what this app presents to it.

The engine knows a caller by one call-metadata entry, `authorization: Bearer <secret>`. The secret is read
from its file for every call, so a new file needs no restart, and it is never kept, logged or part of an
error message.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

from app.core.engine_address import host_port
from app.engine.errors import EngineRefused

NOT_CONFIGURED: Final = "NOT_CONFIGURED"

# gRPC quotes a metadata value it cannot send in its error, so one that is not plain is refused here.
_SENDABLE = re.compile(r"[!-~]+")


def grpc_target(url: str) -> str:
    """`host:port` of an engine address such as `http://ot-engine:8711` (its gRPC listener)."""
    if not url:
        raise EngineRefused("no engine is set up (ENGINE_URL)", reason=NOT_CONFIGURED)
    try:
        return host_port(url)
    except ValueError as exc:
        raise EngineRefused(str(exc), reason=NOT_CONFIGURED) from None


def auth_metadata(secret_file: Path) -> tuple[tuple[str, str], ...]:
    """The metadata that names this app to the engine."""
    try:
        secret = secret_file.read_bytes().strip().decode("ascii", errors="replace")
    except OSError as exc:
        raise EngineRefused(
            f"the engine's secret file {secret_file} cannot be read ({exc.strerror})",
            reason=NOT_CONFIGURED,
        ) from None
    if not _SENDABLE.fullmatch(secret):
        raise EngineRefused(
            f"the engine's secret file {secret_file} must hold one line of visible characters",
            reason=NOT_CONFIGURED,
        )
    return (("authorization", f"Bearer {secret}"),)
