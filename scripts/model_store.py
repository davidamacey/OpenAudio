#!/usr/bin/env python3
"""Fill and check the model store described by ``models/manifest.yaml``.

Two layouts live side by side in the store:

* ``hub``: a Hugging Face cache under ``hub/``, loaded by repository id with ``HF_HOME`` set to the store.
  Files are fetched with ``huggingface_hub.hf_hub_download`` (its resume and locking), and the ``refs/<name>``
  the library resolves offline is written for each pinned commit.
  https://huggingface.co/docs/huggingface_hub/guides/manage-cache
* ``folder``: plain checkpoint files, downloaded to ``<name>.part``, checked and renamed.

Every file has its size and a checksum in the manifest (sha256, or the git blob sha1 Hugging Face reports for
small files), so ``--verify`` needs no network. Nothing is ever deleted.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx
import yaml

TIMEOUT_S = 120
CHUNK = 1 << 20
TASKS = (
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
    "antispoof",
)
STATUSES = ("required", "fallback", "support")
RUNS_ON = ("CPU", "GPU", "data file")
HubFetch = Callable[..., object]


class StoreError(Exception):
    pass


@dataclass(frozen=True)
class File:
    path: str
    size: int
    sha256: str = ""
    git_sha1: str = ""
    dest: str = ""
    url: str = ""


@dataclass(frozen=True)
class Snapshot:
    revision: str
    ref: str
    files: tuple[File, ...]


@dataclass(frozen=True)
class Model:
    id: str
    task: str
    status: str
    licence: str
    gated: bool
    layout: str
    repo: str
    target: str
    homepage: str
    snapshots: tuple[Snapshot, ...]
    # Both are required; the empty default makes a missing one a StoreError in _validate.
    purpose: str = ""  # what OpenAudio uses it for, one line
    runs_on: str = ""  # one of RUNS_ON

    @property
    def size(self) -> int:
        return sum(f.size for s in self.snapshots for f in s.files)

    @property
    def folder(self) -> str:
        if self.layout == "hub":
            return "hub/models--" + self.repo.replace("/", "--")
        return self.target

    def relative(self, snapshot: Snapshot, file: File) -> str:
        if self.layout == "hub":
            return f"{self.folder}/snapshots/{snapshot.revision}/{file.path}"
        return f"{self.target}/{file.dest or file.path}"


def _safe(relative: str) -> str:
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        raise StoreError(f"unsafe path in the manifest: {relative}")
    return relative


def load_manifest(path: Path) -> list[Model]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    models: list[Model] = []
    for entry in data["models"]:
        snapshots = tuple(
            Snapshot(
                revision=str(snap["revision"]),
                ref=str(snap.get("ref", "")),
                files=tuple(File(**file) for file in snap["files"]),
            )
            for snap in entry.pop("snapshots")
        )
        model = Model(
            repo=entry.pop("repo", ""),
            target=entry.pop("target", ""),
            snapshots=snapshots,
            **entry,
        )
        _validate(model)
        models.append(model)
    ids = [m.id for m in models]
    if len(ids) != len(set(ids)):
        raise StoreError("duplicate model id in the manifest")
    return models


def _validate(model: Model) -> None:
    if model.task not in TASKS or model.status not in STATUSES:
        raise StoreError(f"{model.id}: unknown task or status")
    if not model.purpose:
        raise StoreError(f"{model.id}: no purpose")
    if model.runs_on not in RUNS_ON:
        raise StoreError(f"{model.id}: runs_on must be one of {', '.join(RUNS_ON)}")
    if model.layout == "hub" and not (model.repo and all(s.ref for s in model.snapshots)):
        raise StoreError(f"{model.id}: a hub entry needs a repo and a ref per snapshot")
    if model.layout == "folder" and not model.target:
        raise StoreError(f"{model.id}: a folder entry needs a target")
    if model.layout not in ("hub", "folder"):
        raise StoreError(f"{model.id}: unknown layout {model.layout}")
    for snapshot in model.snapshots:
        for part in (model.repo, model.target, snapshot.ref, snapshot.revision):
            _safe(part)
        for file in snapshot.files:
            _safe(file.path)
            _safe(file.dest)
            if not (file.sha256 or file.git_sha1):
                raise StoreError(f"{model.id}: {file.path} has no checksum")
            if model.layout == "folder" and not file.url:
                raise StoreError(f"{model.id}: {file.path} has no url")


def _digest(path: Path, file: File) -> str:
    if file.sha256:
        hasher = hashlib.sha256()
    else:
        # git's blob id, which Hugging Face reports for files that are not stored with LFS.
        hasher = hashlib.sha1(usedforsecurity=False)
        hasher.update(f"blob {path.stat().st_size}\0".encode())
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            hasher.update(chunk)
    return hasher.hexdigest()


def check_file(path: Path, file: File, quick: bool) -> str:
    """The problem with one file of the store, or an empty string."""
    if not path.is_file():
        return "missing"
    size = path.stat().st_size
    if size != file.size:
        return f"size {size}, expected {file.size}"
    if not quick and _digest(path, file) != (file.sha256 or file.git_sha1):
        return "checksum mismatch"
    return ""


def verify_model(model: Model, store: Path, quick: bool = False) -> list[str]:
    problems: list[str] = []
    for snapshot in model.snapshots:
        for file in snapshot.files:
            relative = model.relative(snapshot, file)
            if problem := check_file(store / relative, file, quick):
                problems.append(f"{relative}: {problem}")
        if model.layout == "hub":
            ref = store / model.folder / "refs" / snapshot.ref
            if not ref.is_file() or ref.read_text(encoding="utf-8").strip() != snapshot.revision:
                problems.append(f"{model.folder}/refs/{snapshot.ref}: not {snapshot.revision}")
    return problems


def fetch_url(client: httpx.Client, url: str, dest: Path, file: File) -> None:
    """Download ``url`` to ``<dest>.part``, check it and only then give it its name."""
    if not url.startswith("https://"):
        raise StoreError(f"refusing to download {url}: not https")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    try:
        with client.stream("GET", url) as response, part.open("wb") as out:
            response.raise_for_status()
            for chunk in response.iter_bytes(CHUNK):
                out.write(chunk)
        if problem := check_file(part, file, quick=False):
            raise StoreError(f"{url}: {problem}")
        part.replace(dest)
    except (httpx.HTTPError, OSError) as error:
        raise StoreError(f"{url}: {error}") from error
    finally:
        part.unlink(missing_ok=True)


def http_client() -> httpx.Client:
    # Hugging Face answers /resolve/ with a redirect to its CDN.
    return httpx.Client(
        headers={"User-Agent": "OpenAudio-model-downloader/1.0"},
        follow_redirects=True,
        timeout=TIMEOUT_S,
    )


def _write_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(text, encoding="utf-8")
    part.replace(path)


def _default_hub_fetch() -> HubFetch:
    # Imported here: verifying, listing and writing cards need no Hugging Face library.
    from huggingface_hub import hf_hub_download

    return hf_hub_download


def download_model(
    model: Model, store: Path, client: httpx.Client, hub_fetch: HubFetch | None = None
) -> None:
    """Fetch the files of one entry that are missing or damaged, then check the whole entry."""
    for snapshot in model.snapshots:
        for file in snapshot.files:
            path = store / model.relative(snapshot, file)
            if not check_file(path, file, quick=False):
                continue
            if model.layout == "folder":
                fetch_url(client, file.url, path, file)
                continue
            fetch = hub_fetch or _default_hub_fetch()
            try:
                fetch(
                    repo_id=model.repo,
                    filename=file.path,
                    revision=snapshot.revision,
                    cache_dir=store / "hub",
                    force_download=path.is_file(),
                    token=os.environ.get("HF_TOKEN") or None,
                )
            # huggingface_hub's errors derive from these (huggingface_hub/errors.py); hf_xet raises
            # RuntimeError.
            except (httpx.HTTPError, OSError, ValueError, RuntimeError) as error:
                hint = " (gated: set HF_TOKEN and accept the licence)" if model.gated else ""
                raise StoreError(f"{model.id}: {file.path}: {error}{hint}") from error
        if model.layout == "hub":
            _write_atomically(store / model.folder / "refs" / snapshot.ref, snapshot.revision)
    if problems := verify_model(model, store):
        raise StoreError(f"{model.id}: still wrong after download: " + "; ".join(problems))


def card_notes(cards_dir: Path, model_id: str) -> str:
    """The hand-written part of a card: the repository's file without its title line."""
    path = cards_dir / f"{model_id}.md"
    if not path.is_file():
        raise StoreError(f"{model_id}: no card at {path}")
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith("# "):
        raise StoreError(f"{path}: the first line must be the title")
    return "\n".join(lines[1:]).strip()


def render_card(model: Model, notes: str) -> str:
    revisions = ", ".join(
        f"`{s.revision}`" + (f" (ref `{s.ref}`)" if s.ref else "") for s in model.snapshots
    )
    return (
        f"# {model.id}\n\n"
        "| | |\n|---|---|\n"
        f"| Task | {model.task} |\n"
        f"| Used for | {model.purpose} |\n"
        f"| Runs on | {model.runs_on} |\n"
        f"| Status in OpenAudio | {model.status} |\n"
        f"| Source | {model.homepage} |\n"
        f"| Revision | {revisions} |\n"
        f"| Path | `{model.folder}` |\n"
        f"| Size of the files used | {model.size / 1e9:.2f} GB |\n"
        f"| Licence | {model.licence} |\n"
        f"| Gated upstream | {'yes' if model.gated else 'no'} |\n\n"
        f"{notes}\n"
    )


def render_index(models: list[Model], store: Path) -> str:
    rows = []
    for model in models:
        present = "no" if verify_model(model, store, quick=True) else "yes"
        rows.append(
            f"| [{model.id}](cards/{model.id}.md) | {model.task} | {model.purpose} | {model.status} "
            f"| {model.licence} | {model.size / 1e9:.2f} GB | {model.runs_on} | {present} |"
        )
    return (
        "# OpenAudio models\n\n"
        "Written by `scripts/download-models.sh` from `models/manifest.yaml`; do not edit by hand.\n"
        "`hub/` is a Hugging Face cache (set `HF_HOME` to this folder); the other folders are plain\n"
        "checkpoints. Third-party weights, not trained here. Licences differ; some are non-commercial.\n\n"
        "| Model | Task | Used for | Status | Licence | Size | Runs on | Present |\n"
        "|---|---|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n"
    )


def write_cards(models: list[Model], cards_dir: Path, store: Path) -> None:
    for model in models:
        card = render_card(model, card_notes(cards_dir, model.id))
        _write_atomically(store / "cards" / f"{model.id}.md", card)
    _write_atomically(store / "MODEL_CARD.md", render_index(models, store))


def _walk(folder: Path) -> Iterator[Path]:
    for root, _, names in os.walk(folder):
        for name in names:
            yield Path(root) / name


def list_extra(models: list[Model], store: Path) -> list[str]:
    """Files of the store the manifest does not account for; a folder with none of them is one line.

    Inside a used Hugging Face repository only ``snapshots/`` is compared: blobs, refs and ``.no_exist``
    markers are the cache's own bookkeeping.
    """
    expected: set[Path] = {store / "MODEL_CARD.md"}
    used_folders: dict[Path, Path] = {store / "cards": store / "cards"}
    for model in models:
        folder = store / model.folder
        used_folders[folder] = folder / "snapshots" if model.layout == "hub" else folder
        expected.add(store / "cards" / f"{model.id}.md")
        for snapshot in model.snapshots:
            expected.update(store / model.relative(snapshot, file) for file in snapshot.files)
    extra: list[str] = []
    top: list[Path] = []
    for child in sorted(store.iterdir()):
        top.extend(sorted(child.iterdir()) if child.name == "hub" else [child])
    for entry in top:
        if entry.name == ".locks" or entry in expected:
            continue
        if not entry.is_dir():
            extra.append(str(entry.relative_to(store)))
        elif entry not in used_folders:
            extra.append(f"{entry.relative_to(store)}/")
        else:
            extra.extend(
                str(path.relative_to(store))
                for path in sorted(_walk(used_folders[entry]))
                if path not in expected
            )
    return extra


def run(args: argparse.Namespace, out: Callable[[str], object]) -> int:
    models = load_manifest(args.manifest)
    store: Path = args.store
    selected = [m for m in models if not args.only or m.id in args.only]
    if unknown := set(args.only) - {m.id for m in models}:
        raise StoreError(f"not in the manifest: {', '.join(sorted(unknown))}")
    if not store.is_dir():
        raise StoreError(f"the model store {store} does not exist")
    cards_dir = args.manifest.parent / "cards"

    if args.list_extra:
        for line in list_extra(models, store):
            out(line)
        return 0
    if args.verify:
        failed = 0
        for model in selected:
            problems = verify_model(model, store, quick=args.quick)
            failed += bool(problems)
            out(f"{'BAD' if problems else 'ok '} {model.id}")
            for problem in problems:
                out(f"      {problem}")
        out(f"{len(selected) - failed} of {len(selected)} entries are complete")
        return 1 if failed else 0

    errors: list[str] = []
    if not args.cards:
        with http_client() as client:
            for model in selected:
                out(f"{model.id}: checking")
                try:
                    download_model(model, store, client)
                except StoreError as error:
                    errors.append(str(error))
                    out(f"{model.id}: FAILED")
    write_cards(models, cards_dir, store)
    for error in errors:
        out(f"ERROR: {error}")
    out(f"cards written; {len(errors)} entries failed")
    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--only", action="append", default=[], metavar="ID")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--cards", action="store_true")
    mode.add_argument("--list-extra", action="store_true")
    parser.add_argument("--quick", action="store_true", help="with --verify: sizes only")
    args = parser.parse_args(argv)
    try:
        return run(args, lambda line: sys.stdout.write(line + "\n"))
    except (StoreError, OSError, yaml.YAMLError, KeyError, TypeError) as error:
        sys.stderr.write(f"ERROR: {error}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
