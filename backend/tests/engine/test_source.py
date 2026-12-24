"""What the engine is asked to read, and where it is asked."""

from __future__ import annotations

import uuid

import pytest

from app.core.config import get_settings
from app.engine.config import grpc_target
from app.engine.errors import EngineRefused
from app.engine.source import source_for
from app.storage.base import canonical_key


def test_a_key_becomes_a_path_on_the_shared_volume(monkeypatch: pytest.MonkeyPatch) -> None:
    key = canonical_key(uuid.UUID(int=1))
    assert source_for(key).scratch_path == f"/scratch/openaudio/media/{key}"
    monkeypatch.setattr(get_settings(), "engine_files_root", "/scratch/clients/openaudio/")
    assert source_for(key).scratch_path == f"/scratch/clients/openaudio/media/{key}"


@pytest.mark.parametrize(
    "key", ["", ".", "/etc/passwd", "../scratch/x", "recordings/../../x", "a//b", "./a", "a/"]
)
def test_path_outside_the_library_is_refused(key: str) -> None:
    with pytest.raises(ValueError, match="not a storage key"):
        source_for(key)


@pytest.mark.parametrize(
    ("url", "target"),
    [
        ("http://ot-engine:8711", "ot-engine:8711"),
        ("http://ot-engine/", "ot-engine:8711"),
        ("http://[::1]:9000", "[::1]:9000"),
    ],
)
def test_the_address_of_the_engine(url: str, target: str) -> None:
    assert grpc_target(url) == target


@pytest.mark.parametrize(
    "url", ["", "ot-engine:8711", "https://ot-engine", "http://a:b", "http://x/v1", "http://u:p@x"]
)
def test_an_address_the_client_cannot_use_is_refused(url: str) -> None:
    with pytest.raises(EngineRefused) as caught:
        grpc_target(url)
    assert caught.value.reason == "NOT_CONFIGURED"
