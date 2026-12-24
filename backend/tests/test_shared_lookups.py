"""One copy of each lookup (hardening plan, lane A item 15a): `/v1/outputs` serves files through
`exports.output_file` like `/api/v1/outputs`, and the ask handler picks its listen model with
`ask.listen_key` like the engines list does."""

from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.api.routes import tool as tool_routes
from app.db.enums import JobKind
from app.services import ask, exports
from app.services.served import ServedFile
from app.workers.handlers import asking


def test_tool_outputs_are_served_by_the_exports_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    served = tmp_path / "out.flac"
    served.write_bytes(b"fLaC")
    calls: list[uuid.UUID] = []

    def lookup(_db: Any, _store: Any, output_id: uuid.UUID) -> ServedFile:
        calls.append(output_id)
        return ServedFile(served, "audio/flac", "out.flac")

    monkeypatch.setattr(exports, "output_file", lookup)
    wanted = uuid.uuid4()
    response = tool_routes.output(cast(Any, None), cast(Any, None), wanted)
    assert calls == [wanted] and Path(response.path) == served


class _Stop(Exception):
    pass


def test_the_ask_handler_uses_the_listen_key_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    used: list[str] = []

    class Registry:
        def use(self, key: str) -> Any:
            used.append(key)
            raise _Stop

    monkeypatch.setattr(ask, "listen_key", lambda _settings: "listen/from-the-lookup")
    monkeypatch.setattr(ask, "listen_off_reason", lambda _settings: None)
    monkeypatch.setattr(asking, "_question", lambda *_: 1)
    monkeypatch.setattr(asking, "load_material", lambda *_: SimpleNamespace())
    monkeypatch.setattr(asking.ask_context, "build", lambda *_a, **_k: "")
    monkeypatch.setattr(asking.catalog, "registry", Registry)

    class Session:
        def __enter__(self) -> None:
            return None

        def __exit__(self, *_: object) -> None:
            return None

    ctx = SimpleNamespace(
        params={"question": "what is that sound?"},
        kind=JobKind.ask_audio,
        require_recording=lambda: SimpleNamespace(duration_s=10.0),
        session=Session,
        settings=SimpleNamespace(ask_max_audio_s=600.0),
        progress=lambda *_a, **_k: None,
    )
    with pytest.raises(_Stop):
        asking.run_ask(cast(Any, ctx))
    assert used == ["listen/from-the-lookup"]
