"""Storage interface (plan 3.3). Keys are built from public ids only, never from user file names."""

from __future__ import annotations

import re
from pathlib import Path
from typing import BinaryIO, Protocol
from uuid import UUID


class Storage(Protocol):
    def put(self, key: str, src_path: Path) -> int:
        """Move or copy `src_path` to `key`; return the stored size in bytes."""
        ...

    def open(self, key: str) -> BinaryIO: ...

    def local_path(self, key: str) -> Path: ...

    def exists(self, key: str) -> bool: ...

    def delete_prefix(self, prefix: str) -> int:
        """Delete every object under `prefix`; return how many were removed."""
        ...

    def size(self, key: str) -> int: ...


def recording_prefix(recording_id: UUID) -> str:
    return f"recordings/{recording_id}/"


def original_key(recording_id: UUID, ext: str) -> str:
    return f"{recording_prefix(recording_id)}original.{ext}"


def canonical_key(recording_id: UUID) -> str:
    return f"{recording_prefix(recording_id)}canonical.flac"


def peaks_key(recording_id: UUID) -> str:
    return f"{recording_prefix(recording_id)}peaks.json"


def output_key(output_id: UUID, ext: str) -> str:
    return f"outputs/{output_id}.{ext}"


def clip_key(clip_id: UUID, ext: str) -> str:
    """An uploaded clip to find in the library; the find job deletes it when it is done."""
    return f"clips/{clip_id}.{ext}"


_EXT = re.compile(r"^[a-z0-9]{1,8}$")


def safe_extension(filename: str) -> str:
    """The file name's extension when it is short and plain, else `bin`; never a path part."""
    ext = Path(filename).suffix.lower().lstrip(".")
    return ext if _EXT.match(ext) else "bin"
