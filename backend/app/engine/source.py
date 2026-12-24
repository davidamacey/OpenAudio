"""How the engine finds a recording: the media volume is mounted into it read-only, so a storage key is
sent as a path there and no audio passes through this app."""

from __future__ import annotations

from pathlib import PurePosixPath

from app.core.config import get_settings
from app.engine._gen import engine_pb2 as pb


def source_for(key: str) -> pb.Source:
    """The engine's source for a storage key; ValueError for one that is not a plain relative path."""
    path = PurePosixPath(key)
    if path.is_absolute() or ".." in path.parts or not path.parts or str(path) != key:
        raise ValueError(f"not a storage key: {key!r}")
    # `media` is MEDIA_DIR's folder on the volume (docker-compose.yml mounts the volume at /data).
    root = PurePosixPath(get_settings().engine_files_root)
    return pb.Source(scratch_path=str(root / "media" / path))
