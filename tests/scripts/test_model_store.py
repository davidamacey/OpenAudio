"""The model downloader: every manifest entry's card and offline verify, downloads, extras."""

from __future__ import annotations

import dataclasses
import hashlib
import socket
from pathlib import Path

import httpx
import pytest
from loading import ROOT, load_script

store_module = load_script("model_store.py")
MANIFEST = ROOT / "models/manifest.yaml"
CARDS = ROOT / "models/cards"
MODELS = store_module.load_manifest(MANIFEST)
BY_ID = {model.id: model for model in MODELS}


def serving(body: bytes, status: int = 200) -> httpx.Client:
    """A client whose server answers every request with ``body``."""
    handler = httpx.MockTransport(lambda _: httpx.Response(status, content=body))
    return httpx.Client(transport=handler)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the test used the network")

    monkeypatch.setattr(socket, "socket", refuse)


def content_of(model_id: str, path: str) -> bytes:
    return f"{model_id}/{path}".encode()


def small(model):
    """The entry with its real layout, but tiny known content instead of the weights."""
    snapshots = []
    for snapshot in model.snapshots:
        files = []
        for file in snapshot.files:
            data = content_of(model.id, file.path)
            sha1 = hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False)
            files.append(
                dataclasses.replace(
                    file,
                    size=len(data),
                    sha256=hashlib.sha256(data).hexdigest() if file.sha256 else "",
                    git_sha1=sha1.hexdigest() if file.git_sha1 else "",
                )
            )
        snapshots.append(dataclasses.replace(snapshot, files=tuple(files)))
    return dataclasses.replace(model, snapshots=tuple(snapshots))


def fill(model, store: Path) -> None:
    for snapshot in model.snapshots:
        for file in snapshot.files:
            path = store / model.relative(snapshot, file)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content_of(model.id, file.path))
        if model.layout == "hub":
            ref = store / model.folder / "refs" / snapshot.ref
            ref.parent.mkdir(parents=True, exist_ok=True)
            ref.write_text(snapshot.revision)


def first_path(model, store: Path) -> Path:
    return store / model.relative(model.snapshots[0], model.snapshots[0].files[0])


@pytest.mark.parametrize("model_id", list(BY_ID))
def test_card_of_every_entry_states_what_the_manifest_says(model_id: str) -> None:
    model = BY_ID[model_id]

    card = store_module.render_card(model, store_module.card_notes(CARDS, model_id))

    assert card.startswith(f"# {model_id}\n")
    assert model.licence in card
    assert model.homepage in card
    assert f"| Used for | {model.purpose} |" in card
    assert f"| Runs on | {model.runs_on} |" in card
    assert f"`{model.folder}`" in card
    for snapshot in model.snapshots:
        assert snapshot.revision in card
    assert len(card.split("|\n\n", 1)[1].strip()) > 20, "the card has no notes"


@pytest.mark.parametrize("model_id", list(BY_ID))
def test_verify_of_every_entry_accepts_the_files_and_rejects_damage(
    model_id: str, tmp_path: Path
) -> None:
    model = small(BY_ID[model_id])
    assert store_module.verify_model(model, tmp_path), "an empty store must not verify"
    fill(model, tmp_path)
    assert store_module.verify_model(model, tmp_path) == []

    target = first_path(model, tmp_path)
    data = target.read_bytes()
    target.write_bytes(bytes([data[0] ^ 1]) + data[1:])
    assert store_module.verify_model(model, tmp_path)[0].endswith("checksum mismatch")
    assert store_module.verify_model(model, tmp_path, quick=True) == []

    target.write_bytes(data + b"x")
    assert "size" in store_module.verify_model(model, tmp_path, quick=True)[0]
    target.unlink()
    assert store_module.verify_model(model, tmp_path)[0].endswith("missing")


def test_every_card_file_belongs_to_an_entry() -> None:
    assert {path.stem for path in CARDS.glob("*.md")} == set(BY_ID)


def test_every_task_of_the_plan_has_a_required_model() -> None:
    required = {model.task for model in MODELS if model.status == "required"}

    assert required == set(store_module.TASKS)
    assert required == {
        "enhance",
        "events",
        "diarization",
        "separation",
        "emotion",
        "vad",
        "transcription",
        "quality",
        "language",
        "audio_embedding",
        "captioning",
    }


@pytest.mark.parametrize(
    ("only", "expected"), [([], ["silero-vad", "dpdfnet"]), (["dpdfnet"], ["dpdfnet"])]
)
def test_only_limits_the_download_to_the_named_entries(
    only: list[str], expected: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entries = [BY_ID["silero-vad"], BY_ID["dpdfnet"]]
    fetched: list[str] = []
    monkeypatch.setattr(store_module, "load_manifest", lambda _: entries)
    monkeypatch.setattr(store_module, "download_model", lambda model, *_: fetched.append(model.id))
    monkeypatch.setattr(store_module, "http_client", lambda: serving(b""))
    args = ["--manifest", str(MANIFEST), "--store", str(tmp_path)]

    assert store_module.main(args + [a for i in only for a in ("--only", i)]) == 0

    assert fetched == expected


def two_snapshots():
    """A hub entry pinned at two commits, each under its own ref; no entry of the manifest has two."""
    model = BY_ID["t5-base"]
    snapshot = model.snapshots[0]
    second = dataclasses.replace(snapshot, revision="0" * 39 + "1", ref="other")
    return small(dataclasses.replace(model, snapshots=(snapshot, second)))


def test_verify_fails_when_a_ref_is_wrong(tmp_path: Path) -> None:
    model = two_snapshots()
    fill(model, tmp_path)
    assert store_module.verify_model(model, tmp_path) == []
    (tmp_path / model.folder / "refs/other").write_text("0" * 40)

    assert "refs/other" in store_module.verify_model(model, tmp_path)[0]


def url_entry(sha256: str):
    file = store_module.File(path="w.bin", size=7, sha256=sha256, url="https://host/w.bin")
    snapshot = store_module.Snapshot(revision="r1", ref="", files=(file,))
    return dataclasses.replace(BY_ID["silero-vad"], target="plain", snapshots=(snapshot,))


def test_download_of_a_plain_file_checks_it_and_renames_it(tmp_path: Path) -> None:
    model = url_entry(hashlib.sha256(b"weights").hexdigest())

    store_module.download_model(model, tmp_path, serving(b"weights"))

    assert (tmp_path / "plain/w.bin").read_bytes() == b"weights"
    assert list((tmp_path / "plain").iterdir()) == [tmp_path / "plain/w.bin"]


@pytest.mark.parametrize(("body", "status"), [(b"tampere", 200), (b"missing", 404)])
def test_a_failed_download_leaves_no_file(body: bytes, status: int, tmp_path: Path) -> None:
    model = url_entry(hashlib.sha256(b"weights").hexdigest())

    with pytest.raises(store_module.StoreError, match=r"checksum mismatch|404"):
        store_module.download_model(model, tmp_path, serving(body, status))

    assert list((tmp_path / "plain").iterdir()) == []


def test_download_of_a_hub_entry_pins_the_revision_and_writes_the_ref(tmp_path: Path) -> None:
    model = two_snapshots()
    calls: list[tuple[str, str, bool]] = []

    def fake_fetch(repo_id, filename, revision, cache_dir, force_download, token) -> None:
        calls.append((filename, revision, force_download))
        path = cache_dir / f"models--{repo_id.replace('/', '--')}/snapshots/{revision}/{filename}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content_of(model.id, filename))

    store_module.download_model(model, tmp_path, serving(b""), hub_fetch=fake_fetch)

    assert {(revision, forced) for _, revision, forced in calls} == {
        (snapshot.revision, False) for snapshot in model.snapshots
    }
    refs = tmp_path / model.folder / "refs"
    assert (refs / "main").read_text() == model.snapshots[0].revision
    assert (refs / "other").read_text() == model.snapshots[1].revision


def test_download_replaces_only_the_damaged_file(tmp_path: Path) -> None:
    model = small(BY_ID["t5-base"])
    fill(model, tmp_path)
    damaged = first_path(model, tmp_path)
    damaged.write_bytes(b"broken")
    calls: list[tuple[str, bool]] = []

    def fake_fetch(filename, force_download, **_: object) -> None:
        calls.append((filename, force_download))
        damaged.write_bytes(content_of(model.id, filename))

    store_module.download_model(model, tmp_path, serving(b""), hub_fetch=fake_fetch)

    assert calls == [(model.snapshots[0].files[0].path, True)]


def test_a_refused_gated_download_says_what_to_do(tmp_path: Path) -> None:
    def refuse(**_: object) -> None:
        raise PermissionError("401")

    with pytest.raises(store_module.StoreError, match="set HF_TOKEN and accept the licence"):
        store_module.download_model(
            BY_ID["sam-audio-base"], tmp_path, serving(b""), hub_fetch=refuse
        )


def test_cards_and_index_are_written_and_report_presence(tmp_path: Path) -> None:
    fill(small(BY_ID["silero-vad"]), tmp_path)
    models = [small(BY_ID["silero-vad"]), small(BY_ID["dpdfnet"])]

    store_module.write_cards(models, CARDS, tmp_path)

    index = (tmp_path / "MODEL_CARD.md").read_text()
    rows = {line.split("]")[0].lstrip("| ["): line for line in index.splitlines() if "](" in line}
    assert rows["silero-vad"].endswith("| yes |")
    assert rows["dpdfnet"].endswith("| no |")
    assert f"| {BY_ID['dpdfnet'].purpose} |" in rows["dpdfnet"]
    assert f"| {BY_ID['dpdfnet'].runs_on} |" in rows["dpdfnet"]
    assert (tmp_path / "cards/dpdfnet.md").read_text().startswith("# dpdfnet\n")
    assert "_legacy" not in index


def test_list_extra_names_unlisted_files_and_deletes_nothing(tmp_path: Path) -> None:
    models = [small(BY_ID["t5-base"]), small(BY_ID["silero-vad"])]
    for model in models:
        fill(model, tmp_path)
    repo = tmp_path / models[0].folder
    extras = [
        repo / "snapshots" / models[0].snapshots[0].revision / "pytorch_model.bin",
        tmp_path / "silero/old.jit",
        tmp_path / "hub/models--x--retired/snapshots/a/model.bin",
    ]
    bookkeeping = [repo / "blobs/abc", repo / ".no_exist/r/added_tokens.json"]
    for path in extras + bookkeeping:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")

    lines = store_module.list_extra(models, tmp_path)

    assert sorted(lines) == sorted(
        [
            str(extras[0].relative_to(tmp_path)),
            "silero/old.jit",
            "hub/models--x--retired/",
        ]
    )
    assert all(path.exists() for path in extras)


def test_main_verify_exit_code_and_no_writes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--manifest", str(MANIFEST), "--store", str(tmp_path), "--verify", "--quick"]

    assert store_module.main(args) == 1

    assert f"0 of {len(MODELS)} entries are complete" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == []


def test_main_rejects_an_unknown_entry(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--manifest", str(MANIFEST), "--store", str(tmp_path), "--only", "nope"]

    assert store_module.main(args) == 2

    assert "not in the manifest: nope" in capsys.readouterr().err


def one_entry(tmp_path: Path, fields: str, path: str = "x") -> Path:
    """A manifest of one folder entry with the given ``purpose`` and ``runs_on`` fields."""
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(
        "models:\n"
        "- {id: a, task: vad, status: required, licence: MIT, gated: false, layout: folder,\n"
        f"   target: t, homepage: h, {fields} snapshots: [{{revision: r, files:\n"
        f"   [{{path: '{path}', size: 1, sha256: aa, url: 'https://x/y'}}]}}]}}\n"
    )
    return manifest


DESCRIBED = "purpose: Speech detection, runs_on: CPU,"


@pytest.mark.parametrize("path", ["../x", "/etc/x"])
def test_a_manifest_path_cannot_leave_the_store(path: str, tmp_path: Path) -> None:
    manifest = one_entry(tmp_path, DESCRIBED, path)

    with pytest.raises(store_module.StoreError, match="unsafe path"):
        store_module.load_manifest(manifest)


def test_a_described_entry_loads(tmp_path: Path) -> None:
    [model] = store_module.load_manifest(one_entry(tmp_path, DESCRIBED))

    assert (model.purpose, model.runs_on) == ("Speech detection", "CPU")


@pytest.mark.parametrize(
    ("fields", "wrong"),
    [
        ("runs_on: CPU,", "purpose"),
        ("purpose: '', runs_on: CPU,", "purpose"),
        ("purpose: Speech detection,", "runs_on"),
        ("purpose: Speech detection, runs_on: '',", "runs_on"),
        ("purpose: Speech detection, runs_on: TPU,", "runs_on"),
    ],
)
def test_an_entry_must_say_what_it_is_for_and_where_it_runs(
    fields: str, wrong: str, tmp_path: Path
) -> None:
    with pytest.raises(store_module.StoreError, match=wrong):
        store_module.load_manifest(one_entry(tmp_path, fields))
