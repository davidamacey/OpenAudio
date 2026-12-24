"""The scores of the windows of a run, in one file. Its parts, little-endian and without gaps, for N
windows of L labels:

1. the scores as the engine sent them, FP16 or FP32, row by row: N x L, or N x `top_k` when only the
   highest of each window were asked for, the highest first (the contract's `ScoreTable.values`);
2. only with `top_k`: which label each score is for, uint16, N x `top_k` (`ScoreTable.label_index`);
3. the start of every window in seconds, FP64: N.

The starts are stored and not worked out from a hop: a window whose model failed has no row, and the
last window may lie closer to the one before it."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple
from uuid import UUID, uuid4

import numpy as np

from app.core.hashing import sha256_file
from app.storage.base import Storage, scores_key

# The contract's `TableEncoding`, in lower case.
_DTYPES: dict[str, np.dtype[Any]] = {"f16le": np.dtype("<f2"), "f32le": np.dtype("<f4")}
_START = np.dtype("<f8")
_INDEX = np.dtype("<u2")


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
    # What the engine says of the names and of its rule (`analysis.event_rule`); None: nothing.
    declared: dict[str, Any] | None = None


class WindowScores(NamedTuple):
    """A table as it is read back."""

    starts: np.ndarray  # of the windows, seconds
    values: np.ndarray  # windows x labels, or windows x `top_k`
    # Only with `top_k`, same shape as `values`: the place in `StoredScores.labels` of each score.
    label_index: np.ndarray | None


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
    label_index: bytes = b"",
    declared: dict[str, Any] | None = None,
) -> StoredScores:
    """Store a table: every label of every window or, with `label_index`, the highest of each. The
    caller removes the file (`storage.base.remove_files`) when the transaction with its row fails.
    `ValueError` for a table that is not whole, before anything is written."""
    if encoding not in _DTYPES:
        raise ValueError(f"scores cannot be stored as {encoding!r}")
    starts = np.asarray(start_s, dtype=_START)
    if not np.isfinite(starts).all():
        raise ValueError("a window without a start")
    top_k = _top_k(label_index, len(start_s), len(labels)) if label_index else None
    expected = len(start_s) * (top_k or len(labels)) * _DTYPES[encoding].itemsize
    if len(values) != expected:
        raise ValueError(
            f"{len(start_s)} windows of {top_k or len(labels)} labels take {expected} bytes, "
            f"not {len(values)}"
        )
    table_id = uuid4()
    path = scratch / f"scores-{table_id}.bin"
    with path.open("wb") as out:
        out.write(values)
        out.write(label_index)
        out.write(starts.tobytes())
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
        top_k=top_k,
        declared=declared,
    )


def _top_k(label_index: bytes, rows: int, labels: int) -> int:
    """The scores per window of a table with the highest ones."""
    per_window, rest = divmod(len(label_index), rows * _INDEX.itemsize) if rows else (0, 1)
    if rest or not 1 <= per_window <= labels:
        raise ValueError(f"{len(label_index)} bytes of label indexes for {rows} windows")
    if np.frombuffer(label_index, _INDEX).max() >= labels:
        raise ValueError(f"a label index past the {labels} labels")
    return per_window


def read_scores(store: Storage, stored: StoredScores) -> WindowScores:
    """The scores are mapped, not read: take the columns needed, and compare them as FP32 (an FP16 0.3
    is not 0.3). A label that is not among the `top_k` of a window scored at most the lowest there."""
    dtype, top_k = _DTYPES[stored.encoding], stored.top_k
    shape = (stored.rows, top_k or len(stored.labels))
    if stored.rows == 0:  # an empty file cannot be mapped
        return WindowScores(np.empty(0, _START), np.empty(shape, dtype), None)
    path = store.local_path(stored.storage_key)
    values = np.memmap(path, dtype=dtype, mode="r", shape=shape)
    label_index, offset = None, values.nbytes
    if top_k is not None:
        label_index = np.memmap(path, dtype=_INDEX, mode="r", offset=offset, shape=shape)
        offset += label_index.nbytes
    starts = np.fromfile(path, dtype=_START, count=stored.rows, offset=offset)
    return WindowScores(starts, values, label_index)
