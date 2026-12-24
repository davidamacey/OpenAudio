"""Whether the events of a run may be found again from the scores it stored (no I/O).

The engine declares two things with a table: that its labels are names it shows, and the rule its events
follow. The declaration is stored with the table (`run_scores.declared`):

    {"shown_names": true, "rule": {<feature>: <value>, ...},
     "run": {"on": [..], "off": [..], "step_s": .., "audio_s": ..}}

`run` has the numbers of the engine's own analysis: the limits of each label in the table's order, the time from
window to window, and the end of the audio. `rule` null: the engine says that its events cannot be found again
from this table. Nothing is assumed: a table without a declaration, a feature with another value, one this
list does not know and one that is not stated are all refused.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, Final

import numpy as np

from app.analysis.window_events import Limits, WindowRule


def _count(value: Any) -> bool:
    return type(value) is int and value >= 0


# What `window_events` does, by feature of the engine's rule: the only values it can answer for. Teach it
# another one there first, then add the value here.
IMPLEMENTED: Final[Mapping[str, tuple[bool | int | str, ...] | Callable[[Any], bool]]] = {
    # Of the threshold: what a sound has to stay above once it is heard.
    "off_of_on": lambda value: isinstance(value, int | float) and 0 < value <= 1,
    "steps_per_window": (1,),  # scores finer than a window
    "median_steps": (1,),  # a running median before the threshold
    "gap_steps": _count,  # parts this far apart are one event
    "min_steps": _count,  # shorter events are dropped
    "offset_ms": lambda value: type(value) is int,  # taken off both ends
    "label_thresholds": (False, True),  # the engine's own analysis had one for each label
    "same_name_join": (False,),  # events of labels that are shown under one name are joined
    "whole_step_times": (True,),  # times counted in steps and not read from the windows
    "fp16_peak": (True,),  # an event's score is rounded to FP16, not only for the comparison
    "order": ("start, label",),  # the label's place in the table, not its name
}
_RUN: Final = {"on", "off", "step_s", "audio_s"}


def refusal(declared: Mapping[str, Any] | None) -> str | None:
    """Why the events may not be found again at another threshold, in words; None when they may."""
    if declared is None or declared.get("shown_names") is not True:
        return "this engine version does not say which sound names may be shown"
    rule = declared.get("rule")
    if not isinstance(rule, Mapping):
        return (
            "the sound events of this model cannot be recomputed from its scores; for another threshold, "
            "analyse the recording again"
        )
    # A feature that is new here says more than the ones that are missing with it.
    unlike = set(rule) - set(IMPLEMENTED) or {
        name for name in IMPLEMENTED if name not in rule or not _repeats(name, rule[name])
    }
    if not unlike and set(declared.get("run") or ()) != _RUN:
        unlike = {"run"}
    if unlike:
        return f"the engine finds events in a way this server cannot repeat ({', '.join(sorted(unlike))})"
    return None


def _repeats(feature: str, value: Any) -> bool:
    can = IMPLEMENTED[feature]
    return can(value) if callable(can) else value in can


def window_rule(declared: Mapping[str, Any]) -> WindowRule:
    """The rule of a declaration without a `refusal`."""
    rule, run = declared["rule"], declared["run"]
    return WindowRule(
        own=Limits(np.array(run["on"], np.float32), np.array(run["off"], np.float32)),
        off_of_on=rule["off_of_on"],
        min_steps=rule["min_steps"],
        gap_steps=rule["gap_steps"],
        offset_ms=rule["offset_ms"],
        step_s=run["step_s"],
        audio_s=run["audio_s"],
    )
