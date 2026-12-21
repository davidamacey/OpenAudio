"""Language per segment and which transcriber hears each part (understanding plan 3.3, 3.4).

Standard library only, so OpenTranscribe can copy it unchanged. The flow: `window_plan` cuts speech
into short overlapping windows; a language identifier scores each; `vote` turns the window scores into
spans of one language at one-second resolution; `smooth` gives unsure short spans their neighbour's
language; `plan_chunks` routes each stretch to a transcriber.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace

WINDOW_S = 3.0
HOP_S = 1.0
CELL_S = 1.0
SHORT_S = 3.0  # a span shorter than this ...
LOW_CONFIDENCE = 0.6  # ... and less sure than this takes its neighbour's language
MERGE_GAP_S = 10.0  # same-language spans closer than this join, across pauses between phrases
MINOR_LANGUAGE_S = 5.0  # a language heard for less than this in the whole recording ...
SURE_CONFIDENCE = 0.9  # ... and less sure than this is a misreading
MIN_CHUNK_S = 2.0  # no transcription chunk is shorter
EDGE_PAD_S = 0.5  # audio kept around the first and last chunk


@dataclass(frozen=True)
class LangSpan:
    start_s: float
    end_s: float
    language: str
    confidence: float
    scores: Mapping[str, float]


@dataclass(frozen=True)
class Chunk:
    start_s: float
    end_s: float
    language: str
    model_key: str


def window_plan(
    segments: Sequence[tuple[float, float]],
    window_s: float = WINDOW_S,
    hop_s: float = HOP_S,
    min_s: float = 1.0,
) -> list[tuple[float, float]]:
    """Windows of `window_s` every `hop_s` inside each speech segment; a segment shorter than a
    window is one window when it lasts at least `min_s`, else skipped."""
    out: list[tuple[float, float]] = []
    for start, end in segments:
        length = end - start
        if length < min_s:
            continue
        if length <= window_s:
            out.append((start, end))
            continue
        t = start
        while t + window_s < end:
            out.append((t, t + window_s))
            t += hop_s
        out.append((end - window_s, end))
    return out


def vote(
    segments: Sequence[tuple[float, float]],
    scored: Sequence[tuple[float, float, Mapping[str, float]]],
    cell_s: float = CELL_S,
) -> list[LangSpan]:
    """Spans of one language: each cell of every segment averages the scores of the windows that
    overlap it (weighted by overlap); neighbouring cells of one language join."""
    spans: list[LangSpan] = []
    for seg_start, seg_end in segments:
        t = seg_start
        while t < seg_end - 1e-6:
            c_end = min(seg_end, t + cell_s)
            totals: dict[str, float] = {}
            weight = 0.0
            for w_start, w_end, scores in scored:
                overlap = min(c_end, w_end) - max(t, w_start)
                if overlap <= 0:
                    continue
                weight += overlap
                for lang, p in scores.items():
                    totals[lang] = totals.get(lang, 0.0) + p * overlap
            if weight > 0:
                avg = {k: v / weight for k, v in totals.items()}
                best = max(avg, key=lambda k: avg[k])
                spans.append(LangSpan(t, c_end, best, avg[best], avg))
            t = c_end
    return _join(spans, gap_s=1e-6)


def _top(scores: Mapping[str, float], n: int = 3) -> dict[str, float]:
    return dict(sorted(scores.items(), key=lambda kv: -kv[1])[:n])


def _join(spans: Sequence[LangSpan], gap_s: float) -> list[LangSpan]:
    out: list[LangSpan] = []
    for span in sorted(spans, key=lambda s: s.start_s):
        prev = out[-1] if out else None
        if (
            prev is not None
            and prev.language == span.language
            and span.start_s - prev.end_s < gap_s
        ):
            a, b = prev.end_s - prev.start_s, span.end_s - span.start_s
            conf = (prev.confidence * a + span.confidence * b) / max(a + b, 1e-9)
            keys = set(prev.scores) | set(span.scores)
            scores = {
                k: (prev.scores.get(k, 0.0) * a + span.scores.get(k, 0.0) * b) / max(a + b, 1e-9)
                for k in keys
            }
            out[-1] = LangSpan(prev.start_s, span.end_s, span.language, conf, _top(scores))
        else:
            out.append(replace(span, scores=_top(span.scores)))
    return out


def _drop_minor(spans: list[LangSpan]) -> list[LangSpan]:
    """Spans of a language barely heard take the language of the nearest span that is kept."""
    total: dict[str, float] = {}
    best: dict[str, float] = {}
    for s in spans:
        total[s.language] = total.get(s.language, 0.0) + s.end_s - s.start_s
        best[s.language] = max(best.get(s.language, 0.0), s.confidence)
    heard = {
        lang for lang in total if total[lang] >= MINOR_LANGUAGE_S or best[lang] >= SURE_CONFIDENCE
    }
    kept = [s for s in spans if s.language in heard]
    if not kept:
        return spans

    def nearest(span: LangSpan) -> str:
        return min(kept, key=lambda k: max(k.start_s - span.end_s, span.start_s - k.end_s)).language

    return [s if s.language in heard else replace(s, language=nearest(s)) for s in spans]


def smooth(spans: Sequence[LangSpan]) -> list[LangSpan]:
    """A span under SHORT_S with confidence under LOW_CONFIDENCE takes the language of its longer
    neighbour; then same-language spans less than MERGE_GAP_S apart join."""
    ordered = sorted(spans, key=lambda s: s.start_s)
    fixed: list[LangSpan] = []
    for i, span in enumerate(ordered):
        unsure = span.end_s - span.start_s < SHORT_S and span.confidence < LOW_CONFIDENCE
        neighbours = [n for n in (ordered[i - 1] if i else None, _at(ordered, i + 1)) if n]
        if unsure and neighbours:
            donor = max(neighbours, key=lambda n: n.end_s - n.start_s)
            span = replace(span, language=donor.language)
        fixed.append(span)
    return _join(_drop_minor(fixed), MERGE_GAP_S)


def _at(items: Sequence[LangSpan], i: int) -> LangSpan | None:
    return items[i] if i < len(items) else None


def plan_chunks(
    spans: Sequence[LangSpan],
    parakeet_langs: Collection[str],
    *,
    parakeet_key: str,
    whisper_key: str,
) -> list[Chunk]:
    """Transcription chunks of one language each, at least MIN_CHUNK_S long, covering the time
    between spans (cut at the midpoint), each routed to Parakeet when it knows the language."""
    merged = smooth(spans)
    absorbed: list[LangSpan] = []
    for span in merged:
        if absorbed and span.end_s - span.start_s < MIN_CHUNK_S:
            absorbed[-1] = replace(absorbed[-1], end_s=span.end_s)
        elif absorbed and absorbed[-1].end_s - absorbed[-1].start_s < MIN_CHUNK_S:
            absorbed[-1] = replace(span, start_s=absorbed[-1].start_s)
        else:
            absorbed.append(span)
    absorbed = _join(absorbed, gap_s=float("inf"))
    chunks: list[Chunk] = []
    for i, span in enumerate(absorbed):
        start = (
            max(0.0, span.start_s - EDGE_PAD_S)
            if i == 0
            else (absorbed[i - 1].end_s + span.start_s) / 2
        )
        end = (
            span.end_s + EDGE_PAD_S
            if i == len(absorbed) - 1
            else (span.end_s + absorbed[i + 1].start_s) / 2
        )
        lang = span.language.lower()[:2]
        key = parakeet_key if lang in parakeet_langs else whisper_key
        chunks.append(Chunk(start, end, span.language, key))
    return chunks
