"""Compare the audio engine's voice measures with Praat's, over recordings the engine has measured.

Usage (in the backend container): `python -m app.cli.compare_voice --recordings FILE` (`-` for stdin), with
one recording id a line. For every speaker whose stored measures are the engine's, the same turns are
measured again with Praat, and a table says how far the two are apart. It writes nothing to the database, and
the table names nobody. Run speaker detection first and the voice step as a job of its own after it: the
engine is then asked about the very pieces that are measured here.

Exit codes: 0 within every limit, 1 a limit is missed, 2 bad input or too few recordings.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final
from uuid import UUID

import numpy as np

from app.analysis import voice
from app.db.enums import RecordingStatus
from app.db.session import session_scope
from app.engine.analysis_request import turn_windows
from app.repositories import analysis as repo
from app.repositories import recordings as rec_repo
from app.repositories import speakers as speakers_repo
from app.sound import audio as media_audio
from app.storage.local import get_storage

SAMPLE_RATE: Final = 16000
RECORDINGS: Final = 20
type Figures = Mapping[str, Any]


@dataclass(frozen=True)
class Limit:
    """How far a measure may be from Praat's: a part of Praat's value, or that many dB."""

    most: float | None = None  # None: shown, not judged
    of_every_speaker: bool = False  # else of the median speaker
    absolute: bool = False


# The pitch limit is the one set for this change; the others are the engine's own against Praat.
LIMITS: Final[dict[str, Limit]] = {
    "f0_median_hz": Limit(0.01, of_every_speaker=True),
    "f0_min_hz": Limit(),
    "f0_max_hz": Limit(),
    "f1_hz": Limit(0.03),
    "f2_hz": Limit(0.03),
    "f3_hz": Limit(0.03),
    "hnr_db": Limit(0.5, absolute=True),
    "jitter_pct": Limit(0.10),
    "shimmer_pct": Limit(0.10),
    "voiced_fraction": Limit(),
}


@dataclass
class Differences:
    values: list[float] = field(default_factory=list)
    only_one: int = 0  # speakers of whom one of the two has no value


def compare(pairs: Iterable[tuple[Figures, Figures]]) -> dict[str, Differences]:
    """`pairs`: the engine's figures and Praat's, of one speaker each."""
    found = {name: Differences() for name in LIMITS}
    for ours, praat in pairs:
        for name, limit in LIMITS.items():
            a, b = ours.get(name), praat.get(name)
            if a is not None and b is not None:
                apart = abs(a - b)
                found[name].values.append(apart if limit.absolute else apart / max(abs(b), 1e-9))
            elif a is not b:
                found[name].only_one += 1
    return found


def missed(name: str, found: Differences) -> bool:
    """A measure nobody has a pair of is missed too: nothing was shown."""
    limit = LIMITS[name]
    if limit.most is None:
        return False
    if not found.values:
        return True
    judged = max(found.values) if limit.of_every_speaker else float(np.median(found.values))
    return judged > limit.most


def table(found: Mapping[str, Differences]) -> str:
    lines = [
        f"{'measure':<16}{'limit':>12}{'speakers':>10}{'only one':>10}{'median':>10}{'p95':>10}"
        f"{'worst':>10}  result"
    ]
    for name, differences in found.items():
        limit, values = LIMITS[name], differences.values

        def said(value: float, absolute: bool = limit.absolute) -> str:
            return f"{value:.2f} dB" if absolute else f"{value * 100:.2f} %"

        most = "" if limit.most is None else said(limit.most)
        if limit.of_every_speaker:
            most += " all"
        spread = ["-"] * 3
        if values:
            spread = [said(float(np.quantile(values, q))) for q in (0.5, 0.95, 1.0)]
        result = "shown" if limit.most is None else "MISSED" if missed(name, differences) else "ok"
        lines.append(
            f"{name:<16}{most:>12}{len(values):>10}{differences.only_one:>10}"
            + "".join(f"{s:>10}" for s in spread)
            + f"  {result}"
        )
    return "\n".join(lines)


def of_recording(public_id: UUID) -> list[tuple[Figures, Figures]]:
    """The two sets of figures of each speaker. `ValueError` when there is nothing of the engine's."""
    with session_scope() as db:
        rec = rec_repo.by_public_id(db, public_id)
        if rec is None or rec.status != RecordingStatus.ready or rec.canonical_key is None:
            raise ValueError(f"{public_id}: no such recording, or it is not ready")
        stats = {
            s.id: s.voice_stats
            for s in speakers_repo.of_recording(db, rec.id)
            if s.voice_stats and s.voice_stats.get("source") == "engine"
        }
        path = get_storage().local_path(rec.canonical_key)
        windows = turn_windows(repo.turns_of_current(db, rec.id))
    if not stats:
        raise ValueError(f"{public_id}: no speaker has measures of the engine, run the voice step")
    pairs: list[tuple[Figures, Figures]] = []
    for speaker_id, ours in stats.items():
        parts = [
            voice.measure(media_audio.read_mono(path, SAMPLE_RATE, w.start_s, w.end_s), SAMPLE_RATE)
            for w in windows
            if w.speaker_id == speaker_id
        ]
        pairs.append((ours, voice.summarize(parts).as_dict()))
    return pairs


def read_ids(lines: Iterable[str]) -> list[UUID]:
    return list(dict.fromkeys(UUID(line.strip()) for line in lines if line.strip()))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--recordings", required=True, help="a file with one id a line, or -")
    parser.add_argument("--at-least", type=int, default=RECORDINGS, help="recordings needed")
    args = parser.parse_args(argv)
    try:
        listed = (
            sys.stdin.read() if args.recordings == "-" else Path(args.recordings).read_text("utf-8")
        )
        ids = read_ids(listed.splitlines())
        if len(ids) < max(1, args.at_least):
            raise ValueError(f"{len(ids)} recordings, {max(1, args.at_least)} are needed")
        found = compare(pair for public_id in ids for pair in of_recording(public_id))
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2
    sys.stdout.write(f"{len(ids)} recordings, the engine against Praat\n{table(found)}\n")
    return 1 if any(missed(name, differences) for name, differences in found.items()) else 0


if __name__ == "__main__":
    sys.exit(main())
