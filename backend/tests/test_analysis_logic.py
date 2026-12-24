"""Pure post-processing: events, speaker assignment, emotion spans, trim/split plans, vectors,
alignment, and the model output adapters (no model is loaded)."""

from __future__ import annotations

from typing import Any, ClassVar

import numpy as np
import pytest

from app.analysis import align, logic
from app.analysis.editing import split_plan, trim_plan
from app.analysis.vectors import centroid, cluster
from app.ml.runners.ced import check_labels
from app.ml.runners.emotion import to_emotion
from app.ml.runners.parakeet import segments_from_words, words_from_hypothesis
from app.ml.runners.pyannote import embeddings_by_label, overlap_regions
from app.ml.runners.silero import WINDOW, regions_from_probabilities
from app.ml.runners.whisper import words_from_chunks
from app.ml.runtime import Span, Turn, Word
from app.workers.handlers.analysis import estimate_key
from app.workers.handlers.sound_tools import loudness_gain


def test_windows_cover_the_duration() -> None:
    spans = logic.windows(7.0, 3.0, 1.5)
    assert spans[0] == Span(0.0, 3.0)
    assert spans[-1].end_s == 7.0
    assert logic.windows(0, 3, 1.5) == []


def test_merge_events_joins_consecutive_windows_and_keeps_the_best_confidence() -> None:
    wins = [
        logic.Window(0, 3, {"Cat": 0.4, "Speech": 0.1}),
        logic.Window(1.5, 4.5, {"Cat": 0.8}),
        logic.Window(3, 6, {"Dog": 0.5}),
    ]
    events = logic.merge_events(wins, threshold=0.3)
    assert [(e.label, e.start_s, e.end_s, e.confidence) for e in events] == [
        ("Cat", 0, 4.5, 0.8),
        ("Dog", 3, 6, 0.5),
    ]


def test_assign_speakers_by_overlap_then_nearest() -> None:
    turns = [(0.0, 2.0, 1), (2.0, 5.0, 2)]
    items = [Span(0.5, 1.0), Span(1.8, 2.6), Span(7.0, 7.5)]
    assert logic.assign_speakers(items, turns) == [1, 2, 2]
    assert logic.assign_speakers(items, []) == [None, None, None]


def test_emotion_spans_drop_short_turns_and_cut_long_ones() -> None:
    spans = logic.emotion_spans([(0, 0.3, 1), (1, 71, 2)], min_s=0.5, max_s=30)
    assert spans == [(1, 31, 2), (31, 61, 2), (61, 71, 2)]
    assert logic.emotion_spans([(0, 30.3, 1)], min_s=0.5, max_s=30) == [(0, 30.3, 1)]


def test_speaker_stats() -> None:
    stats = logic.speaker_stats([Turn(0, 1, "A"), Turn(2, 4, "A"), Turn(1, 2, "B")])
    assert stats == {"A": (3.0, 2), "B": (1.0, 1)}


def test_overlap_regions_are_where_two_speakers_talk() -> None:
    turns = [Turn(0, 5, "A"), Turn(4, 8, "B"), Turn(7.5, 9, "C")]
    assert overlap_regions(turns) == [Span(4, 5), Span(7.5, 8)]


def test_embeddings_by_label_refuses_missing_or_empty_rows() -> None:
    good = np.ones((2, 256), dtype=np.float32)
    assert set(embeddings_by_label(["SPEAKER_00", "SPEAKER_01"], good)) == {
        "SPEAKER_00",
        "SPEAKER_01",
    }
    with pytest.raises(RuntimeError, match="no speaker embeddings"):
        embeddings_by_label(["SPEAKER_00"], None)
    with pytest.raises(RuntimeError, match="empty"):
        embeddings_by_label(["SPEAKER_00"], np.zeros((1, 256)))
    with pytest.raises(RuntimeError, match="no embedding row"):
        embeddings_by_label(["A", "B"], np.ones((1, 256)))


def test_ced_labels_must_be_audioset_names() -> None:
    names = {i: f"Class {i}" for i in range(527)}
    assert check_labels(names)[3] == "Class 3"
    with pytest.raises(RuntimeError, match="AudioSet class names"):
        check_labels({i: f"LABEL_{i}" for i in range(527)})


def test_emotion_keeps_english_names_and_drops_unknown() -> None:
    emo = to_emotion({"labels": ["生气/angry", "开心/happy", "<unk>"], "scores": [0.1, 0.7, 0.2]})
    assert (emo.label, emo.confidence) == ("happy", 0.7)
    assert set(emo.scores) == {"angry", "happy"}


class _Hyp:
    timestamp: ClassVar[dict[str, list[dict[str, object]]]] = {
        "word": [
            {"word": "Hello", "start": 0.1, "end": 0.4},
            {"word": "world.", "start": 0.5, "end": 0.9},
        ]
    }


def test_parakeet_words_offset_and_segment_at_sentence_ends() -> None:
    words = words_from_hypothesis(_Hyp(), 10.0)
    assert words[0] == Word(10.1, 10.4, "Hello")
    words += [Word(12.0, 12.3, "Next")]
    segments = segments_from_words(words)
    assert [s.text for s in segments] == ["Hello world.", "Next"]


def test_whisper_chunks_tolerate_a_missing_last_end() -> None:
    words = words_from_chunks(
        [{"text": " hi", "timestamp": (0.0, 0.3)}, {"text": " there", "timestamp": (0.4, None)}],
        5.0,
    )
    assert [(w.word, w.end_s) for w in words] == [("hi", 0.3), ("there", 0.9)]


def test_silero_state_machine_matches_get_speech_timestamps() -> None:
    sr = 16000
    probs = np.array(
        [0.0] * 10 + [0.9] * 30 + [0.0] * 20 + [0.9] * 2 + [0.0] * 10, dtype=np.float32
    )
    regions = regions_from_probabilities(probs, probs.size * WINDOW)
    assert len(regions) == 1  # the 2-window blip is under min_speech (250 ms)
    assert regions[0].start_s == pytest.approx((10 * WINDOW - 480) / sr)
    assert regions[0].end_s == pytest.approx((40 * WINDOW + 480) / sr, abs=WINDOW / sr * 4)


def test_trim_plan_cuts_edges_and_long_pauses() -> None:
    plan = trim_plan([(1.0, 2.0), (6.0, 7.0)], 10.0, edges=True, max_pause_s=1.0, pad_s=0.1)
    assert plan == [(0.9, 2.5), (5.5, 7.1)]
    assert trim_plan([], 10, edges=True, max_pause_s=1, pad_s=0) == []
    assert trim_plan([(1, 2)], 10, edges=False, max_pause_s=None, pad_s=0) == [(0.0, 10)]


def test_split_plan_groups_by_pause_and_caps_length() -> None:
    regions = [(0.0, 1.0), (1.2, 2.0), (3.0, 4.5), (10.0, 10.3)]
    assert split_plan(regions, 20, min_pause_s=0.6, min_clip_s=1.0, max_clip_s=30, pad_s=0) == [
        (0.0, 2.0),
        (3.0, 4.5),
    ]
    long = split_plan([(0, 70)], 70, min_pause_s=0.5, min_clip_s=1, max_clip_s=30, pad_s=0)
    assert long == [(0, 30), (30, 60), (60, 70)]


def test_centroid_and_cluster() -> None:
    a, b = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]
    c = centroid([a, a, b], [1, 1, 2])
    assert c is not None and np.linalg.norm(c) == pytest.approx(1.0)
    assert centroid([]) is None
    labels = cluster([a, [0.99, 0.05, 0], b, [0.02, 1, 0]], threshold=0.8)
    assert labels[0] == labels[1] != labels[2] == labels[3]


def test_alignment_recovers_a_known_offset() -> None:
    """Plan 6 Collections: a known 1.5 s offset within 10 ms."""
    rng = np.random.default_rng(1)
    sr = align.ALIGN_SR
    base = rng.normal(size=sr * 20).astype(np.float32)
    other = base[int(1.5 * sr) :] + 0.1 * rng.normal(size=base.size - int(1.5 * sr)).astype(
        np.float32
    )
    for method in ("correlation", "transient"):
        lag, conf = align.lag_seconds(base, other, method)
        assert lag == pytest.approx(1.5, abs=0.01)
        assert 0 < conf <= 1


def test_timestamp_offset() -> None:
    assert align.timestamp_offset("2026-01-01T10:00:00Z", "2026-01-01T10:00:02.5Z") == 2.5
    assert align.timestamp_offset(None, "2026-01-01T10:00:00Z") is None


def test_loudness_gain_respects_the_true_peak_ceiling() -> None:
    assert loudness_gain(-30.0, -10.0, -16.0) == pytest.approx(9.0)
    assert loudness_gain(-20.0, -20.0, -16.0) == pytest.approx(4.0)
    assert loudness_gain(None, None, -16.0) == 0.0


def test_key_estimate_finds_c_major_from_its_profile() -> None:
    chroma = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    assert estimate_key(chroma) == "C major"
    assert estimate_key(np.roll(chroma, 2)) == "D major"


def test_overlapping_turns_merge_into_one_stretch() -> None:
    from app.analysis.logic import merged_spans

    turns = [(5.0, 9.0, 2), (0.0, 6.0, 1), (12.0, 13.0, 1)]
    assert merged_spans(turns) == [(0.0, 9.0), (12.0, 13.0)]


def _assign_by_walking_all(
    items: list[Span], turns: list[tuple[float, float, int | None]]
) -> list[int | None]:
    """The rule in its plainest form."""
    out: list[int | None] = []
    for item in items:
        near = [t for t in sorted(turns) if t[0] <= item.end_s + 30]
        shared = [logic.overlap(item.start_s, item.end_s, t[0], t[1]) for t in near]
        gaps = [max(t[0] - item.end_s, item.start_s - t[1], 0.0) for t in near]
        if not near:
            out.append(None)
        elif max(shared) > 0:
            out.append(near[shared.index(max(shared))][2])
        else:
            out.append(near[gaps.index(min(gaps))][2])
    return out


def test_speakers_are_the_same_as_by_walking_every_turn() -> None:
    """Nested turns, ties, gaps and spans before the first turn; whole seconds make the ties."""
    rng = np.random.default_rng(45)
    for _ in range(300):
        starts = rng.choice(200, size=rng.integers(0, 13), replace=False)
        turns = [(float(s), float(s + rng.integers(1, 61)), i) for i, s in enumerate(starts)]
        items = [Span(float(s), float(s + rng.integers(1, 10))) for s in rng.integers(0, 260, 15)]
        assert logic.assign_speakers(items, turns) == _assign_by_walking_all(items, turns)


def test_a_long_recording_is_not_walked_from_its_start_for_every_span() -> None:
    """It happens inside a transaction that holds the recording: count the turns looked at."""
    looked = [0]

    class Counted(list[Any]):
        def __getitem__(self, i: Any) -> Any:
            looked[0] += 1
            return super().__getitem__(i)

    n = 2000
    turns = [(float(i), i + 1.0, i) for i in range(n)]
    spans = [Span(float(i), i + 1.0) for i in range(n)]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(logic, "sorted", lambda *a, **k: Counted(sorted(*a, **k)), raising=False)
        assert logic.assign_speakers(spans, turns) == list(range(n))
    assert 0 < looked[0] < 50 * n
