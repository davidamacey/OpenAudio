"""Rows for database tests, built through the ORM (no fixtures files, no committed audio)."""

from __future__ import annotations

import hashlib
import itertools
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.db.enums import Layer, ModelTask, Origin, RecordingStatus, RunStatus, Source
from app.db.models import AnalysisRun, Annotation, ModelVersion, Recording, Speaker

_seq = itertools.count(1)


def recording(db: Session, **kw: Any) -> Recording:
    n = next(_seq)
    values: dict[str, Any] = {
        "name": f"rec {n}",
        "origin": Origin.upload,
        "source_sha256": hashlib.sha256(f"r{n}-{id(db)}".encode()).hexdigest(),
        "status": RecordingStatus.ready,
        "duration_s": 60.0,
        "sample_rate": 16000,
        "channels": 1,
    }
    values.update(kw)
    rec = Recording(**values)
    if rec.status == RecordingStatus.ready and rec.canonical_key is None:
        rec.canonical_key = "recordings/x/canonical.flac"
    db.add(rec)
    db.flush()
    return rec


def run(
    db: Session,
    rec: Recording,
    kind: ModelTask = ModelTask.vad,
    key: str = "test-model",
    like: AnalysisRun | None = None,
) -> AnalysisRun:
    """By a model of its own, or by the one of `like`: only then may their voiceprints be compared."""
    # Unlike recordings, model versions outlive a test that commits: a counter alone would find the ones
    # of an earlier run of the suite.
    name = f"{key}-{next(_seq)}-{uuid4().hex[:8]}"
    model_version_id = like.model_version_id if like is not None else None
    if model_version_id is None:
        mv = ModelVersion(model_key=name, revision="r1", task=kind, licence="test")
        db.add(mv)
        db.flush()
        model_version_id = mv.id
    r = AnalysisRun(
        recording_id=rec.id,
        kind=kind,
        model_version_id=model_version_id,
        params={},
        status=RunStatus.running,
        is_current=False,
    )
    db.add(r)
    db.flush()
    return r


def annotation(db: Session, rec: Recording, start: float, end: float, **kw: Any) -> Annotation:
    values: dict[str, Any] = {
        "recording_id": rec.id,
        "layer": Layer.label,
        "source": Source.human,
        "start_s": start,
        "end_s": end,
        "label": "x",
        "attrs": {},
    }
    values.update(kw)
    ann = Annotation(**values)
    db.add(ann)
    db.flush()
    return ann


def speaker(
    db: Session, rec: Recording, run_row: AnalysisRun, label: str, embedding: list[float] | None
) -> Speaker:
    spk = Speaker(
        recording_id=rec.id,
        run_id=run_row.id,
        local_label=label,
        embedding=embedding,
        speech_s=10.0,
        segment_count=2,
    )
    db.add(spk)
    db.flush()
    return spk


def unit(index: int, dim: int = 256, noise: float = 0.0, seed: int = 0) -> list[float]:
    import numpy as np

    v = np.zeros(dim, dtype=np.float32)
    v[index] = 1.0
    if noise:
        v += noise * np.random.default_rng(seed).normal(size=dim).astype(np.float32)
    return (v / np.linalg.norm(v)).tolist()
