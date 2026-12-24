"""What is kept of an engine run: the words of the contract, the file of window scores, and the order in
which a replaced run's files go."""

from __future__ import annotations

import re
import struct
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import numpy as np
import pytest

from app.db.models.analysis import _CODE, SLOT_STATES, SLOTS
from app.engine._gen import engine_pb2 as pb
from app.storage import scores
from app.storage.base import recording_prefix, remove_files
from app.storage.local import LocalStorage
from app.workers.handlers import analysis, editing

CONTRACT = Path(__file__).resolve().parents[2] / "engine-contract" / "engine.proto"


def _words(field: str) -> list[str]:
    """The codes the contract lists in the comment above a field of `AnalysisSlotReport`."""
    message = CONTRACT.read_text(encoding="utf-8").split("message AnalysisSlotReport {")[1]
    comment = message.split(f"string {field} = ")[0].split(";")[-1]
    return re.findall(r"`([^`]+)`", comment)


def _short(enum: Any, prefix: str) -> list[str]:
    return [n.removeprefix(prefix).lower() for n, number in enum.items() if number]


def test_the_stored_words_are_those_of_the_contract() -> None:
    assert _words("slot") == list(SLOTS)
    assert _short(pb.AnalysisSlotState, "ANALYSIS_SLOT_STATE_") == list(SLOT_STATES)
    assert set(_short(pb.TableEncoding, "TABLE_ENCODING_")) == set(scores._DTYPES)


def test_every_reason_of_the_contract_can_be_stored() -> None:
    reasons = _words("reason")
    assert {"deadline", "not_installed", "result_too_large"} <= set(reasons)
    assert [r for r in reasons if not re.search(_CODE.strip("'"), r)] == []


# A window is missing (its model failed) and the last one lies closer: no hop gives these starts.
STARTS = [0.0, 1.0, 3.0, 3.4]
LABELS = ["Dog", "Speech", "Car"]
NUMBERS = [0.3, 0.1, 0.9, 0.2, 0.7, 0.4, 0.5, 0.8, 0.6, 0.05, 0.95, 0.15]


def _table(encoding: str) -> pb.ScoreTable:
    code = {"f32le": "f", "f16le": "e"}[encoding]
    return pb.ScoreTable(
        slot="events",
        labels=LABELS,
        start_s=STARTS,
        window_s=1.0,
        encoding=pb.TableEncoding.Value(f"TABLE_ENCODING_{encoding.upper()}"),
        values=struct.pack(f"<{len(NUMBERS)}{code}", *NUMBERS),
    )


def _write(store: LocalStorage, tmp: Path, table: pb.ScoreTable, rec: Any) -> scores.StoredScores:
    return scores.write_scores(
        store,
        rec,
        tmp,
        labels=table.labels,
        start_s=table.start_s,
        window_s=table.window_s,
        encoding=pb.TableEncoding.Name(table.encoding).removeprefix("TABLE_ENCODING_").lower(),
        values=table.values,
    )


@pytest.mark.parametrize("encoding", ["f32le", "f16le"])
def test_a_table_comes_back_as_the_engine_sent_it(tmp_path: Path, encoding: str) -> None:
    store, rec, table = LocalStorage(tmp_path / "media"), uuid4(), _table(encoding)
    stored = _write(store, tmp_path, table, rec)
    raw = store.local_path(stored.storage_key).read_bytes()
    assert raw[: len(table.values)] == table.values and len(raw) == stored.size_bytes
    starts, values = scores.read_scores(store, stored)
    assert starts.tolist() == STARTS
    assert isinstance(values, np.memmap) and values.tobytes() == table.values
    speech = values[:, stored.labels.index("Speech")].astype(np.float32)
    assert speech == pytest.approx([0.1, 0.7, 0.8, 0.95], abs=1e-3)
    assert stored.storage_key.startswith(recording_prefix(rec) + "scores/")
    assert list(tmp_path.glob("*.bin")) == []  # moved, not copied


def test_a_recording_too_short_for_a_window_has_an_empty_table(tmp_path: Path) -> None:
    store = LocalStorage(tmp_path / "media")
    stored = _write(
        store,
        tmp_path,
        pb.ScoreTable(labels=LABELS, window_s=1.0, encoding="TABLE_ENCODING_F32LE"),
        uuid4(),
    )
    starts, values = scores.read_scores(store, stored)
    assert (starts.size, values.shape, stored.size_bytes) == (0, (0, 3), 0)


def test_run_scores_shape_is_checked(tmp_path: Path) -> None:
    """A table with a row too few, and one that has only the highest labels of each window."""
    store = LocalStorage(tmp_path / "media")
    short = _table("f32le")
    short.values = short.values[: -4 * len(LABELS)]
    with pytest.raises(ValueError, match="4 windows of 3 labels take 48 bytes, not 36"):
        _write(store, tmp_path, short, uuid4())
    top = _table("f32le")
    top.values = top.values[: 4 * len(STARTS)]
    top.label_index = struct.pack("<4H", 2, 1, 1, 1)
    with pytest.raises(ValueError, match="not 16"):
        _write(store, tmp_path, top, uuid4())
    unknown = _table("f32le")
    unknown.encoding = pb.TABLE_ENCODING_UNSPECIFIED
    with pytest.raises(ValueError, match="unspecified"):
        _write(store, tmp_path, unknown, uuid4())
    assert not (tmp_path / "media").exists()


def test_a_file_that_cannot_be_removed_is_named_and_the_rest_go(
    caplog: pytest.LogCaptureFixture,
) -> None:
    gone: list[str] = []

    class Store:
        def delete_prefix(self, key: str) -> None:
            if key == "recordings/a/scores/1.bin":
                raise PermissionError(13, "Permission denied")
            gone.append(key)

    keys = ["recordings/a/scores/1.bin", "recordings/b/scores/2.bin"]
    assert remove_files(cast(Any, Store()), keys) == keys[:1]
    assert gone == keys[1:] and keys[0] in caplog.text


# --- every caller of `make_current` removes the retired run's files, after its commit -----------

OLD_FILE = "recordings/r/scores/old.bin"


class Ctx:
    """A job context that writes down commits and removed files, in order."""

    def __init__(self, scratch: Path) -> None:
        self.calls: list[str] = []
        self.scratch = scratch
        self.store = self
        self.params: dict[str, Any] = {}
        self.summary: str | None = None
        self.result: dict[str, Any] = {}

    @contextmanager
    def session(self) -> Iterator[None]:
        yield None
        self.calls.append("commit")

    def delete_prefix(self, key: str) -> None:
        self.calls.append(f"remove {key}")

    def require_recording(self) -> Any:
        return SimpleNamespace(id=1, name="r", duration_s=2.0)

    def canonical_path(self) -> Path:
        return self.scratch / "canonical.flac"

    def progress(self, *_a: Any, **_kw: Any) -> None:
        return None

    def add_child_recording(self, *_a: Any, **_kw: Any) -> Any:
        return SimpleNamespace(id=2, public_id=uuid4())


def _finish(ctx: Ctx) -> None:
    analysis.finish_run(cast(Any, ctx), 7, lambda _db: None)


def _clean(ctx: Ctx) -> None:
    ctx.params = {"normalize_lufs": None, "score_quality": False}
    editing.run_clean(cast(Any, ctx))


def _separate(ctx: Ctx) -> None:
    ctx.params = {"prompt": "dog"}
    editing.run_separate(cast(Any, ctx))


@pytest.mark.parametrize("step", [_finish, _clean, _separate])
def test_the_file_of_the_retired_run_goes_after_the_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: Any
) -> None:
    class Model:
        sample_rate, chunk_s = 100, 10.0

        def enhance_file(self, *_a: Any, **_kw: Any) -> None:
            return None

        def separate(self, chunk: np.ndarray, _prompt: str) -> Any:
            return SimpleNamespace(target=chunk, residual=chunk)

    @contextmanager
    def model_run(*_a: Any) -> Iterator[tuple[Model, int]]:
        yield Model(), 7

    ctx = Ctx(tmp_path)

    def make_current(_db: Any, run_id: int) -> list[str]:
        ctx.calls.append(f"retire for {run_id}")
        return [OLD_FILE]

    monkeypatch.setattr(analysis.repo, "make_current", make_current)
    monkeypatch.setattr(editing, "model_run", model_run)
    for name in ("Enhancer", "Separator"):
        monkeypatch.setattr(editing, name, Model)
    monkeypatch.setattr(editing, "_collections", lambda *_: [])
    monkeypatch.setattr(editing.media_audio, "read_mono", lambda *_: np.zeros(200, np.float32))
    monkeypatch.setattr(editing.media_audio, "write_flac", lambda *_: None)
    step(ctx)
    assert ctx.calls == ["retire for 7", "commit", f"remove {OLD_FILE}"]
