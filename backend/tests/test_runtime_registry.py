"""The model registry: VRAM budget, LRU eviction, idle unload, published states."""

from __future__ import annotations

import pytest

from app.db.enums import ModelTask
from app.ml.runtime import ModelRegistry


class FakeRunner:
    task = ModelTask.events
    licence = "test"

    def __init__(self, key: str, vram_gb: float, fail: bool = False) -> None:
        self.key = key
        self.vram_gb = vram_gb
        self.fail = fail
        self.loads = 0
        self.unloads = 0

    @property
    def revision(self) -> str:
        return "r1"

    def load(self) -> None:
        if self.fail:
            raise RuntimeError("weights missing")
        self.loads += 1

    def unload(self) -> None:
        self.unloads += 1


def registry(budget: float) -> tuple[ModelRegistry, list[tuple[str, str, bool]]]:
    events: list[tuple[str, str, bool]] = []
    reg = ModelRegistry(
        budget, idle_timeout_s=60, on_state=lambda k, s, b: events.append((k, s, b))
    )
    return reg, events


def test_loads_once_and_reuses() -> None:
    reg, _ = registry(10)
    a = FakeRunner("a", 2)
    reg.register(a)
    with reg.use("a"):
        pass
    with reg.use("a"):
        pass
    assert a.loads == 1


def test_evicts_the_least_recently_used_idle_model_to_fit() -> None:
    reg, _ = registry(5)
    a, b, c = FakeRunner("a", 2), FakeRunner("b", 2), FakeRunner("c", 3)
    for r in (a, b, c):
        reg.register(r)
    with reg.use("a"):
        pass
    with reg.use("b"):
        pass
    with reg.use("c"):
        pass
    assert a.unloads == 1 and b.unloads == 0
    assert reg.used_gb() == pytest.approx(5)


def test_refuses_when_models_in_use_fill_the_budget() -> None:
    reg, _ = registry(3)
    a, b = FakeRunner("a", 2), FakeRunner("b", 2)
    reg.register(a)
    reg.register(b)
    with reg.use("a"), pytest.raises(MemoryError, match="budget"), reg.use("b"):
        pass


def test_idle_models_unload_after_the_timeout() -> None:
    reg, events = registry(10)
    a = FakeRunner("a", 1)
    reg.register(a)
    with reg.use("a"):
        pass
    assert reg.unload_idle(now=10**9) == ["a"]
    assert a.unloads == 1
    assert ("a", "idle", False) in events


def test_a_failed_load_is_published_and_raised() -> None:
    reg, events = registry(10)
    reg.register(FakeRunner("a", 1, fail=True))
    with pytest.raises(RuntimeError, match="weights missing"), reg.use("a"):
        pass
    assert events[-1] == ("a", "failed", False)
