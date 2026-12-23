"""What Olaf is allowed to answer, and what the API passes on: a library with many copies of one
file must get all of them from Olaf (its own default is 50 per query), and the match list is bounded
and says how many it left out."""

from __future__ import annotations

import json
import uuid
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.schemas.understanding import MAX_MATCHES
from app.services import matches as matches_service
from app.sound import olaf
from app.workers.handlers import fingerprints as handler
from tests.test_understanding_api import make_client

# Looks for its config the way Olaf does (~/.olaf first, then beside the binary) and logs it.
FAKE_OLAF = """#!/bin/sh
config="$HOME/.olaf/olaf_config.json"
[ -f "$config" ] || config="$(dirname "$0")/olaf_config.json"
printf '%s %s\\n' "$1" "$(cat "$config")" >> "$(dirname "$0")/calls.log"
printf '{"matches": []}\\n'
"""
IMAGE_CONFIG = {"db_folder": "/data/db/", "cache_folder": "/data/cache/"}


@pytest.fixture
def image(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder with the fake binary and the image's config, on PATH."""
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "olaf").write_text(FAKE_OLAF)
    (folder / "olaf").chmod(0o755)
    (folder / "olaf_config.json").write_text(json.dumps(IMAGE_CONFIG))
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")
    monkeypatch.setenv("HOME", str(tmp_path / "nobody"))
    return folder


def configs(image: Path, command: str) -> list[dict[str, Any]]:
    lines = (image / "calls.log").read_text().splitlines()
    return [
        json.loads(rest) for name, _, rest in (ln.partition(" ") for ln in lines) if name == command
    ]


def test_a_fingerprint_job_queries_with_room_for_a_whole_library(
    image: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = SimpleNamespace(id=1, public_id=uuid.uuid4(), parent_id=None, duration_s=2.0)
    ctx: Any = SimpleNamespace(
        require_recording=lambda: rec,
        canonical_path=lambda: tmp_path / "a.flac",
        settings=SimpleNamespace(fingerprint_dir=tmp_path / "index"),
        scratch=tmp_path / "scratch",
        session=lambda: nullcontext(None),
        progress=lambda *_, **__: None,
    )
    monkeypatch.setattr(handler, "get_direct_engine", lambda: None)
    monkeypatch.setattr(handler.matches_repo, "lock_index", lambda _engine: nullcontext())
    monkeypatch.setattr(handler.matches_repo, "indexed_originals", lambda *_: {})
    monkeypatch.setattr(handler, "model_run", lambda *_: nullcontext((None, 7)))
    monkeypatch.setattr(handler, "finish_run", lambda *_: None)
    handler.run_fingerprint(ctx)
    (config,) = configs(image, "query")
    assert config == {**IMAGE_CONFIG, "max_results": olaf.FINGERPRINT_MAX_RESULTS}
    assert olaf.FINGERPRINT_MAX_RESULTS >= 500


def test_a_rebuild_keeps_the_library_sizing_in_its_own_folder(image: Path, tmp_path: Path) -> None:
    index = olaf.Olaf.for_library(tmp_path / "home", tmp_path / "fresh")
    index.store(tmp_path / "a.flac", "id")
    (config,) = configs(image, "store")
    assert config["db_folder"] == f"{tmp_path / 'fresh'}/"
    assert config["max_results"] == olaf.FINGERPRINT_MAX_RESULTS


def test_the_match_list_is_bounded_and_counts_what_it_left_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    others = [uuid.uuid4(), uuid.uuid4()]
    rows = [
        SimpleNamespace(
            other_recording_id=i,
            kind="duplicate",
            start_s=0.0,
            end_s=1.0,
            other_start_s=0.0,
            other_end_s=1.0,
            score=1.0,
        )
        for i in (2, 3)
    ]
    asked: list[int] = []

    def of_recording(_db: object, _id: int, *, limit: int) -> tuple[list[Any], int]:
        asked.append(limit)
        return rows, 7

    monkeypatch.setattr(matches_service, "get_row", lambda *_: SimpleNamespace(id=1))
    monkeypatch.setattr(matches_service.repo, "of_recording", of_recording)
    monkeypatch.setattr(
        matches_service.speakers_repo,
        "recording_refs",
        lambda *_: {2: (others[0], "b"), 3: (others[1], "c")},
    )
    out = matches_service.recording_matches(cast(Session, None), uuid.uuid4(), limit=2)
    assert asked == [2]
    assert [m.other.id for m in out.items] == others and out.omitted == 5


@pytest.mark.parametrize("limit", [0, MAX_MATCHES + 1])
def test_the_api_refuses_an_unbounded_match_list(
    monkeypatch: pytest.MonkeyPatch, limit: int
) -> None:
    get_settings.cache_clear()
    with make_client(monkeypatch) as client:
        resp = client.get(f"/api/v1/recordings/{uuid.uuid4()}/matches", params={"limit": limit})
    assert resp.status_code == 422
