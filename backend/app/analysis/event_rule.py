"""Whether the events of a run may be found again from the scores it stored (no I/O).

The engine declares two things with a table: that its labels are names it shows, and the rule its events
follow. The declaration is stored with the table (`run_scores.declared`):

    {"shown_names": true, "rule": {<feature>: <value>, ...}}

`rule` null: the engine says that its events cannot be found again from this table. Nothing is assumed: a
table without a declaration, a feature with another value, one this list does not know and one that is
not stated are all refused.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

import numpy as np

from app.analysis.window_events import OFF_OF_ON

# What `window_events` does, by feature of the engine's rule: the only values it can answer for. Teach it
# another one there first, then add the value here.
IMPLEMENTED: Final[Mapping[str, tuple[bool | int | float | str, ...]]] = {
    # Of the threshold: what a sound has to stay above once it is heard. The arithmetic is FP32, and so
    # may be the number that is sent.
    "off_of_on": (OFF_OF_ON, float(np.float32(OFF_OF_ON))),
    "steps_per_window": (1,),  # scores finer than a window
    "median_steps": (1,),  # a running median before the threshold
    "gap_steps": (0,),  # parts this far apart are one event
    "min_steps": (0, 1),  # shorter events are dropped; none is shorter than its one window
    "offset_ms": (0,),  # taken off both ends
    "label_thresholds": (False,),  # labels with a threshold of their own
    "same_name_join": (False,),  # events of labels that are shown under one name are joined
    "whole_step_times": (False,),  # times counted in steps and not read from the windows
    "fp16_peak": (False,),  # an event's score is rounded to FP16, not only for the comparison
    "order": ("start, score, label",),
}


def refusal(declared: Mapping[str, Any] | None) -> str | None:
    """Why the events may not be found again at another threshold, in words; None when they may."""
    if declared is None or declared.get("shown_names") is not True:
        return "this engine version does not say which sound names may be shown"
    rule = declared.get("rule")
    if not isinstance(rule, Mapping):
        return "the engine says that its events cannot be found again from the stored scores"
    unlike = {
        name for name, values in IMPLEMENTED.items() if name not in rule or rule[name] not in values
    } | (set(rule) - set(IMPLEMENTED))
    if unlike:
        return f"the engine finds events in a way this server cannot repeat ({', '.join(sorted(unlike))})"
    return None
