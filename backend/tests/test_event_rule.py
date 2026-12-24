"""Which tables events may be found again from, and the engine's own answers beside those of this server.

The engine exports its answers with the contract: `engine-contract/event-vectors.json`, required from contract
`VECTORS_SINCE` on. The form this test reads:

    {"cases": [{"name", "labels": [..], "start_s": [..], "window_s", "duration_s",
                "values": [[..] per window], "label_index": [[..] per window] or null,
                "declared": {"shown_names", "rule"}, "threshold",
                "events": [{"label", "start_s", "end_s", "score"}, ..]}, ..]}

`declared` is what this server would store (`analysis.event_rule`). A case whose rule this server does not
implement must be refused; every other one must give the engine's events, in its order.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

import numpy as np
import pytest

from app.analysis.event_rule import IMPLEMENTED, refusal
from app.analysis.window_events import covers, find_events
from app.engine.analysis_result import score_declaration
from app.storage.scores import WindowScores
from tests.engine.analysis_samples import event_table

CONTRACT: Final = Path(__file__).resolve().parents[2] / "engine-contract"
VECTORS_SINCE: Final = (1, 13)

RULE: Final = {name: values[0] for name, values in IMPLEMENTED.items()}
DECLARED: Final[dict[str, Any]] = {"shown_names": True, "rule": RULE}


def version(contract: Path) -> tuple[int, int]:
    lines = (contract / "VERSION").read_text(encoding="utf-8").splitlines()
    major, minor = dict(line.split("=", 1) for line in lines)["contract"].split(".")
    return int(major), int(minor)


def vectors(contract: Path) -> list[dict[str, Any]]:
    file = contract / "event-vectors.json"
    if version(contract) < VECTORS_SINCE and not file.exists():
        return []
    assert file.exists(), f"contract {version(contract)} comes with {file.name}: copy it too"
    cases = json.loads(file.read_text(encoding="utf-8"))["cases"]
    assert cases, f"{file.name} has no cases"
    return cases


def check(case: dict[str, Any]) -> str:
    """Compares one case; answers whether it was `reproduced` or `refused`."""
    declared = case["declared"]
    if declared["rule"] is None or any(
        declared["rule"].get(name, "not stated") not in values
        for name, values in IMPLEMENTED.items()
    ):
        assert refusal(declared) is not None, case["name"]
        return "refused"
    assert refusal(declared) is None, case["name"]
    index = case["label_index"]
    table = WindowScores(
        np.array(case["start_s"], "<f8"),
        np.array(case["values"], "<f4").reshape(len(case["start_s"]), -1),
        None if index is None else np.array(index, "<u2"),
    )
    assert covers(table, case["threshold"]), case["name"]
    found = find_events(
        table, case["labels"], case["window_s"], case["threshold"], case["duration_s"]
    )
    assert [e.label for e in found] == [e["label"] for e in case["events"]], case["name"]
    for mine, engines in zip(found, case["events"], strict=True):
        assert (mine.start_s, mine.end_s, mine.confidence) == pytest.approx(
            (engines["start_s"], engines["end_s"], engines["score"]), abs=1e-6
        ), case["name"]
    return "reproduced"


def test_every_answer_of_the_engine_is_reproduced_or_refused() -> None:
    cases = vectors(CONTRACT)
    assert bool(cases) == (
        version(CONTRACT) >= VECTORS_SINCE or (CONTRACT / "event-vectors.json").exists()
    )
    assert {check(case) for case in cases} <= {"reproduced", "refused"}


# --- the reader itself, until the engine's file is here ------------------------------------------

CASE: Final[dict[str, Any]] = {
    "name": "two sounds, the first over two windows",
    "labels": ["Dog", "Car"],
    "start_s": [0.0, 1.0, 2.0],
    "window_s": 1.0,
    "duration_s": 2.5,
    "values": [[0.5, 0.0], [0.45, 0.1], [0.0, 0.9]],
    "label_index": None,
    "declared": DECLARED,
    "threshold": 0.5,
    "events": [
        {"label": "Dog", "start_s": 0.0, "end_s": 2.0, "score": 0.5},
        {"label": "Car", "start_s": 2.0, "end_s": 2.5, "score": 0.9},
    ],
}
TOP: Final[dict[str, Any]] = CASE | {
    "values": [[0.5], [0.45], [0.9]],
    "label_index": [[0], [0], [1]],
    "threshold": 0.95,
    "events": [],
}


def folder(tmp: Path, contract: str, cases: list[dict[str, Any]] | None) -> Path:
    (tmp / "VERSION").write_text(f"engine=0.9.0\ncontract={contract}\nsha256=0\n")
    if cases is not None:
        (tmp / "event-vectors.json").write_text(json.dumps({"cases": cases}))
    return tmp


def test_the_file_is_read_when_it_is_there_and_missed_when_it_must_be(tmp_path: Path) -> None:
    assert vectors(folder(tmp_path, "1.12", None)) == []
    for contract in ("1.13", "1.20", "2.0"):
        with pytest.raises(AssertionError, match="copy it too"):
            vectors(folder(tmp_path, contract, None))
    with pytest.raises(AssertionError, match="no cases"):
        vectors(folder(tmp_path, "1.13", []))
    for contract in ("1.12", "1.13"):
        assert vectors(folder(tmp_path, contract, [CASE])) == [CASE]


@pytest.mark.parametrize("case", [CASE, CASE | {"threshold": 0.9, "events": CASE["events"][1:]}])
def test_a_case_with_other_answers_fails(case: dict[str, Any]) -> None:
    assert check(case) == "reproduced"
    late = [case["events"][0] | {"start_s": 0.25}, *case["events"][1:]]
    for wrong in (case["events"][:-1], late, [e | {"score": 0.51} for e in case["events"]]):
        with pytest.raises(AssertionError):
            check(case | {"events": wrong})


def test_a_case_with_only_the_highest_scores() -> None:
    with pytest.raises(AssertionError, match="two sounds"):
        check(TOP)  # one score of each window says nothing at 0.95
    assert check(TOP | {"values": [[0.5], [0.45], [0.7]]}) == "reproduced"


@pytest.mark.parametrize(
    ("feature", "value"),
    [
        ("off_of_on", 0.5),
        ("steps_per_window", 25),
        ("median_steps", 5),
        ("gap_steps", 1),
        ("min_steps", 2),
        ("offset_ms", 40),
        ("label_thresholds", True),
        ("same_name_join", True),
        ("whole_step_times", True),
        ("fp16_peak", True),
        ("order", "start, label"),
    ],
)
def test_a_rule_this_server_lacks_a_part_of_is_refused_by_name(feature: str, value: Any) -> None:
    other = DECLARED | {"rule": RULE | {feature: value}}
    assert f"({feature})" in (refusal(other) or "")
    assert check(CASE | {"declared": other}) == "refused"
    unsaid = {name: v for name, v in RULE.items() if name != feature}
    assert f"({feature})" in (refusal(DECLARED | {"rule": unsaid}) or "")


def test_what_is_not_declared_is_refused() -> None:
    assert refusal(DECLARED) is None
    assert refusal(DECLARED | {"rule": RULE | {"min_steps": 1}}) is None
    assert refusal(DECLARED | {"rule": RULE | {"off_of_on": float(np.float32(0.8))}}) is None
    unnamed = "this engine version does not say which sound names may be shown"
    for nothing in (None, {}, {"rule": RULE}, DECLARED | {"shown_names": False}):
        assert refusal(nothing) == unnamed
    # Not `true` but something that counts as true.
    assert refusal(DECLARED | {"shown_names": "no"}) == unnamed
    for rule in (None, [], "engine"):
        assert "cannot be found again" in (refusal(DECLARED | {"rule": rule}) or "")
    assert "(new_step)" in (refusal(DECLARED | {"rule": RULE | {"new_step": 0}}) or "")


def test_contract_1_12_declares_nothing() -> None:
    assert score_declaration(event_table()) is None
