"""Quality aggregation, synthetic speaker scores and search grouping (understanding plan A6, A7, A9)."""

from __future__ import annotations

import numpy as np
import pytest

from app.analysis.scoring import (
    SILENT_DBFS,
    Hit,
    QualityWindow,
    bounded,
    group_hits,
    rms_dbfs,
    speaker_scores,
    speech_parts,
    synthetic_hint,
    total_quality,
)


def test_mos_is_weighted_by_speech_and_aesthetics_by_length() -> None:
    windows = [
        QualityWindow(0, 10, 9.0, 4.0, {"pq": 8.0}),
        QualityWindow(10, 20, 1.0, 2.0, {"pq": 4.0}),
        QualityWindow(20, 25, 0.0, None, {"pq": 2.0}),
    ]
    total = total_quality(windows)
    assert total.speech_mos == pytest.approx((4.0 * 9 + 2.0 * 1) / 10)
    assert total.axes["pq"] == pytest.approx((8 * 10 + 4 * 10 + 2 * 5) / 25)
    assert total.axes["cu"] is None and total.speech_s == pytest.approx(10.0)


def test_no_speech_means_no_mos() -> None:
    assert total_quality([QualityWindow(0, 10, 0.0, None, {"pq": 5.0})]).speech_mos is None


def test_stored_windows_are_bounded() -> None:
    windows = [QualityWindow(i * 10.0, i * 10.0 + 10, 5.0, 3.0, {"pq": 6.0}) for i in range(3000)]
    stored = bounded(windows, 1440)
    assert len(stored) <= 1440
    assert stored[0]["start_s"] == 0.0 and stored[-1]["end_s"] == 30000.0
    assert stored[0]["speech_mos"] == pytest.approx(3.0)


def test_speech_parts_clip_to_the_window() -> None:
    assert speech_parts(10, 20, [(0, 12), (15, 16), (19, 30), (40, 50)]) == [
        (10, 12),
        (15, 16),
        (19, 20),
    ]


def test_speaker_score_is_the_duration_weighted_mean() -> None:
    scores = speaker_scores([(1, 8.0, 0.9), (1, 2.0, 0.4), (2, 5.0, 0.1), (None, 3.0, 1.0)])
    assert scores == {1: pytest.approx(0.8), 2: pytest.approx(0.1)}


def test_the_hint_sentence() -> None:
    assert synthetic_hint(0.912).startswith("Possibly synthetic voice (score 0.91). Detectors")
    assert synthetic_hint(0.9).endswith("treat this as a hint, not proof.")


def test_silence_is_below_the_floor_and_a_tone_is_not() -> None:
    assert rms_dbfs(np.zeros(1600, np.float32)) < SILENT_DBFS
    assert rms_dbfs(0.1 * np.ones(1600, np.float32)) == pytest.approx(-20.0)


def test_adjacent_windows_merge_and_recordings_rank_by_best_range() -> None:
    hits = [
        Hit(1, 0, 10, 0.3),
        Hit(1, 5, 15, 0.5),
        Hit(1, 40, 50, 0.2),
        Hit(2, 100, 110, 0.9),
    ]
    groups = group_hits(hits, 10)
    assert [g.recording_id for g in groups] == [2, 1]
    assert groups[1].ranges == [(0.0, 15.0, 0.5), (40.0, 50.0, 0.2)]
    assert len(group_hits(hits, 1)) == 1
