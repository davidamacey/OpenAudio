"""The arithmetic of `app.cli.compare_voice`, on made-up figures."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from app.cli import compare_voice
from app.cli.compare_voice import LIMITS, compare, main, missed, table

PRAAT = dict.fromkeys(LIMITS, 100.0)


def off_by(**parts: float) -> tuple[dict[str, Any], dict[str, Any]]:
    """The engine's figures that far above Praat's: a part of the value, or dB."""
    ours = {k: v + parts.get(k, 0.0) * (1 if k == "hnr_db" else v) for k, v in PRAAT.items()}
    return ours, PRAAT


def verdicts(*pairs: tuple[dict[str, Any], dict[str, Any]]) -> set[str]:
    return {name for name, found in compare(pairs).items() if missed(name, found)}


def test_equal_figures_miss_nothing() -> None:
    assert verdicts(off_by()) == set()


@pytest.mark.parametrize(
    ("name", "inside", "outside"),
    [
        ("f0_median_hz", 0.009, 0.011),
        ("f1_hz", 0.029, 0.031),
        ("f2_hz", -0.029, -0.031),
        ("f3_hz", 0.029, 0.031),
        ("hnr_db", -0.49, -0.51),
        ("jitter_pct", 0.099, 0.101),
        ("shimmer_pct", -0.099, -0.101),
    ],
)
def test_each_limit_is_where_the_cards_put_it(name: str, inside: float, outside: float) -> None:
    assert verdicts(off_by(**{name: inside})) == set()
    assert verdicts(off_by(**{name: outside})) == {name}


def test_pitch_is_judged_by_every_speaker_and_the_rest_by_the_median_one() -> None:
    one_bad = off_by(f0_median_hz=0.5, jitter_pct=0.5)
    assert verdicts(off_by(), off_by(), one_bad) == {"f0_median_hz"}
    assert verdicts(off_by(), one_bad, one_bad) == {"f0_median_hz", "jitter_pct"}


def test_a_figure_only_one_of_them_has_is_counted_and_not_compared() -> None:
    ours, praat = off_by()
    found = compare([(ours | {"f1_hz": None}, praat), (ours, praat)])
    assert (len(found["f1_hz"].values), found["f1_hz"].only_one) == (1, 1)
    both = compare([(ours | {"f1_hz": None}, praat | {"f1_hz": None})])
    assert (both["f1_hz"].values, both["f1_hz"].only_one) == ([], 0)


def test_a_measure_nobody_was_compared_on_is_missed() -> None:
    ours, praat = off_by()
    assert verdicts((ours | {"f1_hz": None}, praat)) == {"f1_hz"}
    assert verdicts() == {name for name, limit in LIMITS.items() if limit.most is not None}


def test_the_table_has_a_line_for_every_measure() -> None:
    lines = table(compare([off_by(jitter_pct=0.2, f0_min_hz=0.4)])).splitlines()
    rows = {line.split()[0]: line for line in lines[1:]}
    assert rows.keys() == LIMITS.keys()
    assert rows["jitter_pct"].endswith("MISSED") and "20.00 %" in rows["jitter_pct"]
    assert rows["hnr_db"].endswith("ok") and "0.50 dB" in rows["hnr_db"]
    assert rows["f0_min_hz"].endswith("shown") and "40.00 %" in rows["f0_min_hz"]


@pytest.mark.parametrize(("apart", "code"), [(0.0, 0), (0.5, 1)])
def test_the_exit_code_says_whether_a_limit_is_missed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    apart: float,
    code: int,
) -> None:
    ids = [str(uuid4()) for _ in range(20)]
    listed = tmp_path / "ids"
    listed.write_text("\n".join([*ids, "", ids[0]]))
    asked: list[str] = []

    def of_recording(public_id: object) -> list[Any]:
        asked.append(str(public_id))
        return [off_by(f2_hz=apart)]

    monkeypatch.setattr(compare_voice, "of_recording", of_recording)
    assert main(["--recordings", str(listed)]) == code
    out = capsys.readouterr().out
    assert asked == ids and "20 recordings" in out
    assert not any(public_id in out for public_id in ids)


def test_too_few_or_unreadable_recordings_are_no_comparison(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    listed = tmp_path / "ids"
    listed.write_text(str(uuid4()))
    assert main(["--recordings", str(listed)]) == 2
    assert "20 are needed" in capsys.readouterr().err
    listed.write_text("not an id")
    assert main(["--recordings", str(listed)]) == 2
    assert main(["--recordings", str(tmp_path / "nowhere")]) == 2
