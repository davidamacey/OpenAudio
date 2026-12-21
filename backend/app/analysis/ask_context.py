"""What the ask engines are told (understanding plan 3.3): the analysis of a recording as text within
a character budget, the prompts, and the labels every answer carries.

The read engine never hears the audio, so its prompt says so and tells it to say when the analysis
does not hold the answer. The listen engine gets a short version of the same context beside the audio.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

LISTEN_LABEL = "AI answer from the audio"
READ_LABEL = (
    "AI answer from the analysis (transcript, speakers, events, emotion); it did not hear the audio"
)

READ_SYSTEM = (
    "You answer questions about one audio recording. You did not hear the audio. All you have is "
    "the machine analysis below: a transcript with speakers and times, sound events, emotion, "
    "languages, quality scores and captions. Answer only from it, cite times as m:ss where they "
    "help, and say plainly when the analysis does not contain the answer (for example a sound that "
    "no event or caption mentions). Keep the answer short."
)
CAPTION_PROMPT = (
    "Describe this audio in two or three sentences: who or what is heard, the setting, the main "
    "sounds and, if there is speech, what it is about."
)
LISTEN_SYSTEM = "Answer the question about the audio briefly and only from what you hear."

CUT_MARKER = "[... {shown} of {total} transcript segments shown; the rest was cut to fit ...]"


@dataclass(frozen=True)
class Line:
    start_s: float
    end_s: float
    text: str
    who: str | None = None


@dataclass
class Material:
    """The analysis of a recording, already read from the database."""

    name: str
    duration_s: float
    transcript: list[Line] = field(default_factory=list)
    events: list[Line] = field(default_factory=list)
    emotions: list[Line] = field(default_factory=list)
    languages: list[Line] = field(default_factory=list)
    captions: list[Line] = field(default_factory=list)
    speakers: list[str] = field(default_factory=list)
    quality: str | None = None


def clock(seconds: float) -> str:
    whole = int(max(0.0, seconds))
    hours, rest = divmod(whole, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else f"{rest // 60}:{rest % 60:02d}"


def _in_range(lines: Sequence[Line], start_s: float | None, end_s: float | None) -> list[Line]:
    lo = start_s if start_s is not None else float("-inf")
    hi = end_s if end_s is not None else float("inf")
    return [ln for ln in lines if ln.end_s > lo and ln.start_s < hi]


def _fmt(line: Line) -> str:
    who = f" {line.who}:" if line.who else ""
    return f"[{clock(line.start_s)}-{clock(line.end_s)}]{who} {line.text}"


def _section(title: str, lines: Sequence[Line]) -> str:
    if not lines:
        return f"{title}: none found."
    return f"{title}:\n" + "\n".join(_fmt(ln) for ln in lines)


def build(
    material: Material, budget_chars: int, start_s: float | None = None, end_s: float | None = None
) -> str:
    """The analysis as text of at most `budget_chars`. Everything but the transcript is kept (it is
    short); transcript segments are kept from the start and the rest replaced by a marker."""
    scope = (
        f" (only {clock(start_s or 0)} to {clock(end_s or material.duration_s)})"
        if start_s is not None or end_s is not None
        else ""
    )
    head = [
        f"Recording: {material.name}, {clock(material.duration_s)} long{scope}.",
        f"Speakers: {', '.join(material.speakers) if material.speakers else 'none found'}.",
        f"Quality: {material.quality or 'not scored'}.",
        _section("Languages", _in_range(material.languages, start_s, end_s)),
        _section("Captions", _in_range(material.captions, start_s, end_s)),
        _section("Sound events", _in_range(material.events, start_s, end_s)),
        _section("Emotion", _in_range(material.emotions, start_s, end_s)),
    ]
    text = "\n\n".join(head)[: max(0, budget_chars - 200)]
    lines = _in_range(material.transcript, start_s, end_s)
    if not lines:
        return text + "\n\nTranscript: none found."
    room = budget_chars - len(text) - len("\n\nTranscript:\n") - len(CUT_MARKER) - 20
    kept: list[str] = []
    used = 0
    for ln in lines:
        row = _fmt(ln)
        if used + len(row) + 1 > room:
            break
        kept.append(row)
        used += len(row) + 1
    body = "\n".join(kept)
    if len(kept) < len(lines):
        body += ("\n" if body else "") + CUT_MARKER.format(shown=len(kept), total=len(lines))
    return f"{text}\n\nTranscript:\n{body}"


def read_messages(question: str, context: str) -> list[dict[str, str]]:
    """Chat messages for the read engine (OpenAI-compatible)."""
    return [
        {"role": "system", "content": READ_SYSTEM},
        {"role": "user", "content": f"{context}\n\nQuestion: {question}"},
    ]
