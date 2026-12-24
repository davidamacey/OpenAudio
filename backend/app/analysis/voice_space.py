"""Which voiceprints may be compared.

A voiceprint is a direction in the space of the model that made it: the model version of its speaker's run
(`speakers.run_id`, `analysis_runs.model_version_id`). Between two models the angle says nothing about the
voice, so nothing compares, averages or groups across spaces, unless the pair is listed here.

A pair is added only after the same recordings went through both models and every speaker's two voiceprints
had a cosine of at least 0.99, on each of at least five recordings, each model's compared with the other's.
`scripts/test/compare_voiceprints.sql` measures it.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Final

Space = tuple[str, str]  # a model's key and revision, as in `model_versions`

COMPATIBLE_VOICEPRINTS: Final[Collection[frozenset[Space]]] = ()


def listed() -> set[Space]:
    """Every space that is compatible with another."""
    return {space for pair in COMPATIBLE_VOICEPRINTS for space in pair}


def partners(space: Space) -> set[Space]:
    """The other spaces whose voiceprints may stand beside those of `space`."""
    return {other for pair in COMPATIBLE_VOICEPRINTS if space in pair for other in pair} - {space}
