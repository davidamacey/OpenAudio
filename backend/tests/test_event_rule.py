"""Which tables events may be found again from, and the engine's own answers beside those of this server.

The engine exports its answers with the contract, `engine-contract/event-vectors.json`: tables of scores with what
the engine declares of them, a threshold (null: the run's own limits), and its events at it. `refuse` says why there
are none to make. Every case goes the way of a real table, from the message to the events.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final, cast
from uuid import uuid4

import numpy as np
import pytest

from app.analysis.event_rule import refusal, window_rule
from app.analysis.window_events import covers, find_events
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_result import score_declaration
from app.storage.local import LocalStorage
from app.storage.scores import read_scores, write_scores
from tests.engine.analysis_samples import event_table

CONTRACT: Final = Path(__file__).resolve().parents[2] / "engine-contract"
VECTORS_SINCE: Final = (1, 13)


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


def message(case: dict[str, Any]) -> pb.ScoreTable:
    """The table of a case as the engine sends it."""
    index = case["label_index"]
    return pb.ScoreTable(
        slot="events",
        labels=case["labels"],
        start_s=case["start_s"],
        window_s=case["window_s"],
        encoding=pb.TABLE_ENCODING_F32LE,
        values=np.array(case["values"], "<f4").tobytes(),
        label_index=b"" if index is None else np.array(index, "<u2").tobytes(),
        label_names=case["label_names"],
        events_from_scores=case["events_from_scores"],
        window_rule=case["window_rule"],
    )


def check(case: dict[str, Any], tmp: Path) -> str:
    """Compares one case; answers whether it was `reproduced`, or why it was refused."""
    name, table = case["name"], message(case)
    declared = score_declaration(table)
    said = declared or {"shown_names": False, "rule": None}
    assert {part: said[part] for part in ("shown_names", "rule")} == case["declared"], name
    if case["refuse"] in ("undeclared", "not_reproducible"):
        assert refusal(declared) is not None, name
        return case["refuse"]
    assert refusal(declared) is None, name
    assert declared is not None
    store = LocalStorage(tmp / "media")
    stored = write_scores(
        store,
        uuid4(),
        tmp,
        labels=table.labels,
        start_s=table.start_s,
        window_s=table.window_s,
        encoding="f32le",
        values=table.values,
        label_index=table.label_index,
    )
    scores = read_scores(store, stored)
    # As the database gives it back.
    rule = window_rule(json.loads(json.dumps(declared)))
    limits = rule.own if case["threshold"] is None else rule.at(case["threshold"])
    if case["refuse"] == "top_bound":
        assert not covers(scores, limits), name
        return case["refuse"]
    assert case["refuse"] is None, f"{name}: this server does not know {case['refuse']!r}"
    assert covers(scores, limits), name
    found = find_events(scores, stored.labels, rule, limits)
    assert [
        {"start_s": e.start_s, "end_s": e.end_s, "label": e.label, "score": e.confidence}
        for e in found
    ] == case["events"], name
    return "reproduced"


CASES: Final = {case["name"]: case for case in vectors(CONTRACT)}


def test_the_contract_comes_with_its_answers() -> None:
    assert version(CONTRACT) >= VECTORS_SINCE
    assert len(CASES) == len(vectors(CONTRACT)) >= 17


@pytest.mark.parametrize("name", CASES)
def test_every_answer_of_the_engine_is_reproduced_or_refused(name: str, tmp_path: Path) -> None:
    assert check(CASES[name], tmp_path) == (CASES[name]["refuse"] or "reproduced")


# --- the reader itself ----------------------------------------------------------------------------

CASE: Final[dict[str, Any]] = CASES["order"]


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


def test_a_case_with_other_answers_or_of_an_unknown_kind_fails(tmp_path: Path) -> None:
    first, *rest = CASE["events"]
    late, louder = first | {"start_s": 0.25}, first | {"score": 0.7505}
    for wrong in (rest, [late, *rest], [louder, *rest], [*rest, first]):
        with pytest.raises(AssertionError, match="order"):
            check(CASE | {"events": wrong}, tmp_path)
    other = CASE["declared"] | {"rule": CASE["declared"]["rule"] | {"median_steps": 5}}
    with pytest.raises(AssertionError, match="order"):
        check(CASE | {"declared": other}, tmp_path)
    with pytest.raises(AssertionError, match="does not know 'too_new'"):
        check(CASE | {"refuse": "too_new", "events": None}, tmp_path)


# --- what is refused ------------------------------------------------------------------------------

UNNAMED: Final = "this engine version does not say which sound names may be shown"
NOT_REPRODUCIBLE: Final = "the sound events of this model cannot be recomputed from its scores"


def of(table: pb.ScoreTable) -> str:
    return refusal(score_declaration(table)) or ""


def declared() -> dict[str, Any]:
    found = score_declaration(event_table(events="WINDOW_RULE"))
    assert found is not None and refusal(found) is None
    return found


@pytest.mark.parametrize(
    ("feature", "value"),
    [
        ("off_of_on", 1.5),
        ("off_of_on", 0),
        ("steps_per_window", 25),
        ("median_steps", 5),
        ("gap_steps", -1),
        ("min_steps", 1.5),
        ("offset_ms", None),
        ("label_thresholds", "some"),
        ("same_name_join", True),
        ("whole_step_times", False),
        ("fp16_peak", False),
        ("order", "start, score, label"),
    ],
)
def test_a_rule_this_server_lacks_a_part_of_is_refused_by_name(feature: str, value: Any) -> None:
    whole = declared()
    rule = whole["rule"]
    assert f"({feature})" in (refusal(whole | {"rule": rule | {feature: value}}) or "")
    unsaid = {name: v for name, v in rule.items() if name != feature}
    assert f"({feature})" in (refusal(whole | {"rule": unsaid}) or "")


def test_what_is_not_declared_is_refused() -> None:
    whole = declared()
    for nothing in (None, {}, {"rule": whole["rule"]}, whole | {"shown_names": False}):
        assert refusal(nothing) == UNNAMED
    # Not `true` but something that counts as true.
    assert refusal(whole | {"shown_names": "no"}) == UNNAMED
    for rule in (None, [], "engine"):
        assert NOT_REPRODUCIBLE in (refusal(whole | {"rule": rule}) or "")
    assert "(new_step)" in (refusal(whole | {"rule": whole["rule"] | {"new_step": 0}}) or "")
    for run in (None, {}, {"on": [0.5], "off": [0.4], "step_s": 1.0}, whole["run"] | {"more": 1}):
        assert "(run)" in (refusal(whole | {"run": run}) or "")


def test_contract_1_12_declares_nothing() -> None:
    old = event_table(events="UNSPECIFIED")
    assert score_declaration(old) is None
    assert of(old) == UNNAMED


def test_a_model_whose_events_are_not_in_its_scores_says_so() -> None:
    said = of(event_table(events="NOT_REPRODUCIBLE"))
    assert said.startswith(NOT_REPRODUCIBLE) and "engine version" not in said


def test_half_a_declaration_and_values_of_a_newer_engine_are_refused() -> None:
    for names in (0, 2):
        table = event_table(events="WINDOW_RULE")
        table.label_names = cast(Any, names)
        assert of(table) == UNNAMED
    for kind in (0, 3):
        table = event_table(events="WINDOW_RULE")
        table.events_from_scores = cast(Any, kind)
        assert "cannot repeat (events_from_scores)" in of(table)


@pytest.mark.parametrize("wrong", ["no rule", "a label short", "a name twice", "nan", "no step"])
def test_a_rule_that_does_not_fit_its_table_is_malformed(wrong: str) -> None:
    table = event_table(events="WINDOW_RULE")
    if wrong == "no rule":
        table.ClearField("window_rule")
    elif wrong == "a label short":
        del table.window_rule.off[-1]
    elif wrong == "a name twice":
        table.labels[1] = table.labels[0]
    elif wrong == "nan":
        table.window_rule.on[3] = float("nan")
    else:
        table.window_rule.step_s = 0
    with pytest.raises(ValueError, match="a rule"):
        score_declaration(table)
