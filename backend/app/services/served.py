"""A file a route streams back (FileResponse does HTTP Range)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ServedFile:
    path: Path
    media_type: str
    filename: str | None = None
