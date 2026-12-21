"""Helpers shared by runners: file revisions and torch device handling (imported lazily)."""

from __future__ import annotations

import gc
import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Any


@lru_cache
def file_revision(path: Path) -> str:
    """sha256 prefix of a weights file: the revision recorded for plain-file models."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return f"sha256:{digest.hexdigest()[:16]}"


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
