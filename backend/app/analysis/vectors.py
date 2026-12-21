"""Voice embedding arithmetic: centroids, weighted merges and threshold clustering. Pure numpy/scipy."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def normalise(v: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(v))
    return v / norm if norm > 0 else v


def centroid(
    vectors: Sequence[Sequence[float]], weights: Sequence[float] | None = None
) -> list[float] | None:
    """Weighted mean of unit-length vectors, unit length again (cosine geometry)."""
    if not vectors:
        return None
    arr = np.asarray(vectors, dtype=np.float64)
    arr = arr / np.clip(np.linalg.norm(arr, axis=1, keepdims=True), 1e-12, None)
    w = (
        np.ones(len(arr))
        if weights is None
        else np.clip(np.asarray(weights, dtype=np.float64), 1e-6, None)
    )
    mean = normalise((arr * w[:, None]).sum(axis=0) / w.sum()).astype(np.float32)
    return [float(x) for x in mean]


def cluster(vectors: Sequence[Sequence[float]], threshold: float) -> list[int]:
    """Average-linkage agglomerative clustering on cosine distance; vectors whose similarity is at
    least `threshold` end in one cluster. Returns a cluster index per vector (0-based)."""
    n = len(vectors)
    if n == 0:
        return []
    if n == 1:
        return [0]
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import pdist

    arr = np.asarray(vectors, dtype=np.float64)
    tree = linkage(pdist(arr, metric="cosine"), method="average")
    labels = fcluster(tree, t=1.0 - threshold, criterion="distance")
    order: dict[int, int] = {}
    return [order.setdefault(int(lbl), len(order)) for lbl in labels]
