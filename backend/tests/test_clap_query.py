"""The words a search by description is asked with."""

from __future__ import annotations

import numpy as np
import pytest

from app.core.config import get_settings
from app.ml.runners.clap import Clap2Embedder, query_forms


def test_a_query_is_asked_in_three_forms() -> None:
    assert query_forms("  a dog barking ") == [
        "a dog barking",
        "the sound of a dog barking",
        "audio of a dog barking",
    ]
    assert query_forms("SIREN")[1] == "the sound of siren"


def test_the_forms_of_each_text_become_one_unit_vector(monkeypatch: pytest.MonkeyPatch) -> None:
    clap = Clap2Embedder(get_settings())
    rows = {"rain": [1, 0], "the sound of rain": [0, 1], "audio of rain": [0, 1]}
    rows |= {"wind": [1, 0], "the sound of wind": [1, 0], "audio of wind": [1, 0]}
    monkeypatch.setattr(
        clap, "_encode_text", lambda texts: np.asarray([rows[t] for t in texts], np.float32)
    )
    rain, wind = clap.embed_text(["rain", "wind"])
    np.testing.assert_allclose(rain, np.array([1, 2]) / np.sqrt(5), rtol=1e-6)
    np.testing.assert_allclose(wind, [1, 0], rtol=1e-6)
