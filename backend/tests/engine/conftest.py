from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from app.engine.client import EngineClient
from tests.engine.fake_engine import SECRET, FakeEngine, serving


@pytest.fixture
def engine() -> FakeEngine:
    return FakeEngine()


@pytest.fixture
def secret_file(tmp_path: Path) -> Path:
    path = tmp_path / "secret"
    path.write_text(SECRET + "\n")
    return path


@pytest.fixture
def client(engine: FakeEngine, secret_file: Path) -> Iterator[EngineClient]:
    with serving(engine) as target:
        client = EngineClient(target, secret_file, tick_s=0.01)
        yield client
        client.close()
