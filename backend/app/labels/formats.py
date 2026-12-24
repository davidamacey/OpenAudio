"""Label file formats (A10): RTTM, Audacity labels, CSV, JSON, SRT, WebVTT and Praat TextGrid.

`render` and `parse` round-trip the fields each format can carry (times to the millisecond for the
subtitle formats). Pure functions over `LabelItem`, no database.
RTTM: NIST RT-09 ("SPEAKER file 1 onset duration <NA> <NA> name <NA> <NA>"); Audacity label track
text export (start TAB end TAB label); TextGrid: Praat long text format with one IntervalTier per
layer (overlapping rows go to extra tiers `layer-2`, `layer-3`).
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from app.db.enums import Layer

FORMAT_EXTENSIONS = {
    "rttm": ("rttm", "text/plain"),
    "audacity": ("txt", "text/plain"),
    "csv": ("csv", "text/csv"),
    "json": ("json", "application/json"),
    "srt": ("srt", "application/x-subrip"),
    "vtt": ("vtt", "text/vtt"),
    "textgrid": ("TextGrid", "text/plain"),
}


@dataclass(frozen=True)
class LabelItem:
    start_s: float
    end_s: float
    label: str
    layer: Layer | None = None
    confidence: float | None = None
    speaker: str | None = None
    attrs: dict[str, Any] = field(default_factory=dict)


# ---- render --------------------------------------------------------------------------------------


def _clock(seconds: float, sep: str) -> str:
    ms = round(seconds * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def _subtitle_text(item: LabelItem) -> str:
    text = item.label.replace("\r", " ").replace("\n", " ").strip()
    return f"{item.speaker}: {text}" if item.speaker else text


def render(fmt: str, items: Sequence[LabelItem], *, name: str, duration_s: float) -> str:
    rows = sorted(items, key=lambda i: (i.start_s, i.end_s, i.label))
    if fmt == "rttm":
        file_id = re.sub(r"\s+", "_", name) or "recording"
        return "".join(
            f"SPEAKER {file_id} 1 {i.start_s:.3f} {i.end_s - i.start_s:.3f} <NA> <NA> "
            f"{re.sub(r'\s+', '_', i.speaker or i.label or 'unknown')} <NA> <NA>\n"
            for i in rows
        )
    if fmt == "audacity":
        return "".join(f"{i.start_s:.6f}\t{i.end_s:.6f}\t{i.label}\n" for i in rows)
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(["start_s", "end_s", "layer", "label", "speaker", "confidence"])
        for i in rows:
            writer.writerow(
                [
                    f"{i.start_s:.6f}",
                    f"{i.end_s:.6f}",
                    i.layer.value if i.layer else "",
                    i.label,
                    i.speaker or "",
                    "" if i.confidence is None else f"{i.confidence:.4f}",
                ]
            )
        return buf.getvalue()
    if fmt == "json":
        return json.dumps(
            {
                "recording": name,
                "duration_s": duration_s,
                "annotations": [
                    {
                        "start_s": i.start_s,
                        "end_s": i.end_s,
                        "layer": i.layer.value if i.layer else None,
                        "label": i.label,
                        "speaker": i.speaker,
                        "confidence": i.confidence,
                        "attrs": i.attrs,
                    }
                    for i in rows
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
    if fmt in ("srt", "vtt"):
        rows = [i for i in rows if i.label.strip()]  # a mark without words is no subtitle
    if fmt == "srt":
        return "".join(
            f"{n}\n{_clock(i.start_s, ',')} --> {_clock(i.end_s, ',')}\n{_subtitle_text(i)}\n\n"
            for n, i in enumerate(rows, start=1)
        )
    if fmt == "vtt":
        cues = "".join(
            f"{_clock(i.start_s, '.')} --> {_clock(i.end_s, '.')}\n{_subtitle_text(i)}\n\n"
            for i in rows
        )
        return f"WEBVTT\n\n{cues}"
    if fmt == "textgrid":
        return _render_textgrid(rows, duration_s)
    raise ValueError(f"unknown label format {fmt!r}")


def _tiers(rows: Sequence[LabelItem]) -> list[tuple[str, list[LabelItem]]]:
    tiers: list[tuple[str, list[LabelItem]]] = []
    for item in rows:
        base = item.layer.value if item.layer else "label"
        for name, members in tiers:
            if name.split("-")[0] == base and members[-1].end_s <= item.start_s + 1e-9:
                members.append(item)
                break
        else:
            count = sum(1 for n, _ in tiers if n.split("-")[0] == base)
            tiers.append((base if count == 0 else f"{base}-{count + 1}", [item]))
    return tiers


def _q(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


def _render_textgrid(rows: Sequence[LabelItem], duration_s: float) -> str:
    xmax = max([duration_s, *(i.end_s for i in rows)])
    tiers = _tiers(rows)
    out = [
        'File type = "ooTextFile"',
        'Object class = "TextGrid"',
        "",
        "xmin = 0",
        f"xmax = {xmax}",
        "tiers? <exists>",
        f"size = {len(tiers)}",
        "item []:",
    ]
    for t, (name, members) in enumerate(tiers, start=1):
        intervals: list[tuple[float, float, str]] = []
        cursor = 0.0
        for m in members:
            if m.start_s > cursor + 1e-9:
                intervals.append((cursor, m.start_s, ""))
            intervals.append((m.start_s, m.end_s, m.label))
            cursor = m.end_s
        if cursor < xmax - 1e-9:
            intervals.append((cursor, xmax, ""))
        out += [
            f"    item [{t}]:",
            '        class = "IntervalTier"',
            f"        name = {_q(name)}",
            "        xmin = 0",
            f"        xmax = {xmax}",
            f"        intervals: size = {len(intervals)}",
        ]
        for n, (a, b, text) in enumerate(intervals, start=1):
            out += [
                f"        intervals [{n}]:",
                f"            xmin = {a}",
                f"            xmax = {b}",
                f"            text = {_q(text)}",
            ]
    return "\n".join(out) + "\n"


# ---- parse ---------------------------------------------------------------------------------------


def _layer(value: str | None) -> Layer | None:
    if not value:
        return None
    base = value.split("-")[0].strip().lower()
    return Layer(base) if base in Layer.__members__ else None


def _seconds(clock: str) -> float:
    parts = clock.strip().replace(",", ".").split(":")
    if len(parts) == 2:
        parts.insert(0, "0")
    h, m, s = parts
    return int(h) * 3600 + int(m) * 60 + float(s)


def _speaker_split(text: str) -> tuple[str | None, str]:
    match = re.match(r"^(SPEAKER_\d+|[A-Z][\w .'-]{0,40}):\s+(.*)$", text, re.S)
    return (match.group(1), match.group(2)) if match else (None, text)


def _parse_cues(text: str) -> list[LabelItem]:
    items = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        timing = next((n for n, ln in enumerate(lines) if "-->" in ln), None)
        if timing is None:
            continue
        start, end = lines[timing].split("-->")
        body = " ".join(lines[timing + 1 :]).strip()
        speaker, words = _speaker_split(body)
        items.append(
            LabelItem(
                start_s=_seconds(start),
                end_s=_seconds(end.split()[0]),
                label=words,
                layer=Layer.transcript,
                speaker=speaker,
            )
        )
    return items


def _parse_textgrid(text: str) -> list[LabelItem]:
    items: list[LabelItem] = []
    tier = None
    for block in re.split(r"\n\s*(?=item \[\d+\]:|intervals \[\d+\]:)", text):
        name = re.search(r'name = "((?:[^"]|"")*)"', block)
        if name and "IntervalTier" in block:
            tier = name.group(1).replace('""', '"')
        interval = re.search(
            r'xmin = ([\d.eE+-]+)\s+xmax = ([\d.eE+-]+)\s+text = "((?:[^"]|"")*)"', block
        )
        if interval and block.lstrip().startswith("intervals"):
            label = interval.group(3).replace('""', '"')
            if label.strip():
                items.append(
                    LabelItem(
                        start_s=float(interval.group(1)),
                        end_s=float(interval.group(2)),
                        label=label,
                        layer=_layer(tier),
                    )
                )
    return items


def parse(fmt: str, text: str) -> list[LabelItem]:
    items: list[LabelItem]
    if fmt == "rttm":
        items = []
        for line in text.splitlines():
            parts = line.split()
            if len(parts) >= 8 and parts[0] == "SPEAKER":
                start, dur = float(parts[3]), float(parts[4])
                items.append(
                    LabelItem(start, start + dur, parts[7], layer=Layer.speaker, speaker=parts[7])
                )
    elif fmt == "audacity":
        items = []
        for line in text.splitlines():
            if not line.strip() or line.startswith("\\"):
                continue  # Audacity writes "\ freq" lines for spectral selections
            parts = line.split("\t")
            if len(parts) < 2:
                raise ValueError(f"not an Audacity label line: {line!r}")
            items.append(
                LabelItem(float(parts[0]), float(parts[1]), parts[2] if len(parts) > 2 else "")
            )
    elif fmt == "csv":
        items = []
        for row in csv.DictReader(io.StringIO(text)):
            conf = row.get("confidence") or ""
            items.append(
                LabelItem(
                    start_s=float(row["start_s"]),
                    end_s=float(row["end_s"]),
                    label=row.get("label") or "",
                    layer=_layer(row.get("layer")),
                    speaker=row.get("speaker") or None,
                    confidence=float(conf) if conf else None,
                )
            )
    elif fmt == "json":
        data = json.loads(text)
        rows = data.get("annotations", []) if isinstance(data, dict) else data
        items = [
            LabelItem(
                start_s=float(r["start_s"]),
                end_s=float(r["end_s"]),
                label=str(r.get("label") or ""),
                layer=_layer(r.get("layer")),
                speaker=r.get("speaker"),
                confidence=r.get("confidence"),
                attrs=dict(r.get("attrs") or {}),
            )
            for r in rows
        ]
    elif fmt in ("srt", "vtt"):
        items = _parse_cues(text)
    elif fmt == "textgrid":
        items = _parse_textgrid(text)
    else:
        raise ValueError(f"unknown label format {fmt!r}")
    bad = [i for i in items if not (0 <= i.start_s < i.end_s)]
    if bad:
        raise ValueError(f"{len(bad)} labels have a start not before their end")
    if any(i.confidence is not None and not 0 <= i.confidence <= 1 for i in items):
        raise ValueError("confidence must be between 0 and 1")
    return items
