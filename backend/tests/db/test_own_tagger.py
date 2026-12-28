"""Sound events from this app's own model, on a server without the audio engine."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from sqlalchemy.orm import Session

from app.db.enums import JobKind, JobStatus, Layer, ModelTask, RequestedVia
from app.jobs import flow
from app.schemas.recordings import AnalyzeOptions
from app.workers.context import JobContext
from app.workers.handlers import analysis
from tests.db import factories
from tests.db.understand_job import labels, run_it, runs

pytestmark = pytest.mark.db


class Tagger:
    """Knows no thresholds: it gives the probability of every sound."""

    key, revision, licence = "mispeech/ced-base", "r1", "apache-2.0"
    sample_rate, window_s = 16_000, 10.0

    def tag_window(self, _audio: np.ndarray) -> dict[str, float]:
        return {"Dog": 0.31, "Bell": 0.29}


@pytest.mark.parametrize(
    ("asked", "used", "heard"),
    [(None, 0.3, ["Dog"]), (0.25, 0.25, ["Bell", "Dog"]), (0.35, 0.35, [])],
)
def test_without_a_choice_its_threshold_is_the_one_it_always_had(
    committed: Callable[[], Session],
    sent: list,
    media: Any,
    monkeypatch: pytest.MonkeyPatch,
    asked: float | None,
    used: float,
    heard: list[str],
) -> None:
    @contextmanager
    def use(_key: str) -> Iterator[Tagger]:
        yield Tagger()

    registry = SimpleNamespace(use=use, unload_all=lambda: None)
    monkeypatch.setattr(analysis.catalog, "registry", lambda: registry)
    monkeypatch.setattr(analysis, "EventTagger", Tagger)
    monkeypatch.setattr(JobContext, "canonical_path", lambda _self: None)
    monkeypatch.setattr(analysis.media_audio, "read_mono", lambda *_: np.zeros(16_000))
    db = committed()
    rec = factories.recording(db, duration_s=2.0)
    options = AnalyzeOptions(event_threshold=asked).model_dump()
    row = flow.create(
        db, JobKind.events, {"options": options}, via=RequestedVia.ui, recording_id=rec.id
    )
    db.commit()
    assert run_it(db, row).status == JobStatus.succeeded, row.error
    assert runs(db, rec, ModelTask.events)[0].params == {"threshold": used}
    assert sorted(str(label) for label in labels(db, rec, Layer.event)) == heard
