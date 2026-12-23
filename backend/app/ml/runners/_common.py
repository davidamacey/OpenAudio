"""Helpers shared by runners: file revisions and torch device handling (imported lazily)."""

from __future__ import annotations

import gc
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.hashing import sha256_file


def file_revision(path: Path) -> str:
    """sha256 prefix of a weights file: the revision recorded for plain-file models."""
    stat = path.stat()
    return _revision(path, stat.st_size, stat.st_mtime_ns)


@lru_cache
def _revision(path: Path, _size: int, _mtime_ns: int) -> str:
    """Hashed once per version of the file: size and mtime are the cache key, so weights replaced
    at the same path are hashed again."""
    return f"sha256:{sha256_file(path)[:16]}"


def snapshot_revision(path: Path) -> str:
    """A Hugging Face snapshot folder is named by its commit sha."""
    return path.name


def cuda_device() -> Any:
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError("no CUDA device is visible to this worker; GPU models need one")
    return torch.device("cuda")


def free_cuda() -> None:
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except ImportError:
        pass


class MissingModel(FileNotFoundError):
    """The weights are not in the model store; run scripts/download-models.sh."""


class HubSnapshot:
    """For runners whose weights are one Hugging Face snapshot in the store: the folder and the
    revision (the snapshot's commit). Set `repo` and `settings`."""

    repo: str
    settings: Any

    def _snapshot(self) -> Path:
        from app.ml.catalog import hf_snapshot

        snap = hf_snapshot(self.settings, self.repo)
        if snap is None:
            raise MissingModel(f"{self.repo} is not in the model store")
        return snap

    @property
    def revision(self) -> str:
        return snapshot_revision(self._snapshot())
