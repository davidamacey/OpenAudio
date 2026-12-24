"""The scores of the windows of a run, in one file. Its parts, little-endian and without gaps, for N
windows of L labels:

1. the scores as the engine sent them, FP16 or FP32, row by row: N x L, or N x `top_k` when only the
   highest of each window were asked for (the contract's `ScoreTable.values`);
2. only with `top_k`: which label each score is for, uint16, N x `top_k` (`ScoreTable.label_index`);
3. the start of every window in seconds, FP64: N.

Tables with `top_k` have a row in the database but are not written or read here yet.

The starts are stored and not worked out from a hop: a window whose model failed has no row, and the
last window may lie closer to the one before it."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import numpy as np

from app.core.hashing import sha256_file
from app.storage.base import Storage, scores_key

# The contract's `TableEncoding`, in lower case.
_DTYPES: dict[str, np.dtype[Any]] = {"f16le": np.dtype("<f2"), "f32le": np.dtype("<f4")}
_START = np.dtype("<f8")


@dataclass(frozen=True)
class StoredScores:
    """A file of scores and how to read it; the `run_scores` row of its run."""

    labels: list[str]
    window_s: float
    rows: int
    encoding: str
    storage_key: str
    sha256: str
    size_bytes: int
    top_k: int | None = None  # scores per window; None: one for every label


def write_scores(
    store: Storage,
    recording_id: UUID,
    scratch: Path,
    *,
    labels: Sequence[str],
    start_s: Sequence[float],
    window_s: float,
    encoding: str,
    values: bytes,
) -> StoredScores:
    """Store a table that has every label of every window; the caller removes the file
    (`storage.base.remove_files`) when the transaction with its row fails."""
    if encoding not in _DTYPES:
        raise ValueError(f"scores cannot be stored as {encoding!r}")
    expected = len(start_s) * len(labels) * _DTYPES[encoding].itemsize
    if len(values) != expected:
        raise ValueError(
            f"{len(start_s)} windows of {len(labels)} labels take {expected} bytes, "
            f"not {len(values)}"
        )
    table_id = uuid4()
    path = scratch / f"scores-{table_id}.bin"
    with path.open("wb") as out:
        out.write(values)
        out.write(np.asarray(start_s, dtype=_START).tobytes())
    digest = sha256_file(path)
    key = scores_key(recording_id, table_id)
    return StoredScores(
        labels=list(labels),
        window_s=window_s,
        rows=len(start_s),
        encoding=encoding,
        storage_key=key,
        sha256=digest,
        size_bytes=store.put(key, path),
    )


def read_scores(store: Storage, stored: StoredScores) -> tuple[np.ndarray, np.ndarray]:
    """(window starts, scores as windows x labels). The scores are mapped, not read: take the columns
    needed, and compare them as FP32 (an FP16 0.3 is not 0.3)."""
    if stored.top_k is not None:
        raise ValueError("a table with only the highest scores of each window cannot be read yet")
    dtype, shape = _DTYPES[stored.encoding], (stored.rows, len(stored.labels))
    if stored.rows == 0:  # an empty file cannot be mapped
        return np.empty(0, _START), np.empty(shape, dtype)
    path = store.local_path(stored.storage_key)
    values = np.memmap(path, dtype=dtype, mode="r", shape=shape)
    starts = np.fromfile(path, dtype=_START, count=stored.rows, offset=values.nbytes)
    return starts, values
