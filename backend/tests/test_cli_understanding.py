"""The backfill step list and the fingerprint index swap (understanding plan A8, A11)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.cli.backfill import parse_steps
from app.cli.fingerprints import swap


def test_steps_parse_in_order_without_repeats() -> None:
    assert parse_steps("fingerprint, quality,embed,quality") == ["fingerprint", "quality", "embed"]


@pytest.mark.parametrize("raw", ["", "fingerprint,teleport", " , "])
def test_unknown_or_empty_steps_are_refused(raw: str) -> None:
    with pytest.raises(ValueError, match="unknown steps"):
        parse_steps(raw)


def test_swap_moves_the_fresh_index_into_place(tmp_path: Path) -> None:
    live, fresh = tmp_path / "db", tmp_path / "db.rebuild-1"
    live.mkdir()
    (live / "data.mdb").write_text("old")
    fresh.mkdir()
    (fresh / "data.mdb").write_text("new")
    old = swap(fresh, live)
    assert (live / "data.mdb").read_text() == "new"
    assert old is not None and (old / "data.mdb").read_text() == "old"
    assert not fresh.exists()


def test_swap_into_an_empty_place(tmp_path: Path) -> None:
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    assert swap(fresh, tmp_path / "db") is None
    assert (tmp_path / "db").is_dir()
