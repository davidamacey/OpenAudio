#!/usr/bin/env python3
"""Write the documentation site's generated pages from the repository's own files.

* ``docs-site/docs/api-reference/routes.md`` from ``backend/openapi.json`` (the exported API contract)
* ``docs-site/docs/models/overview.md`` from ``models/manifest.yaml`` (the model store)

Both pages are committed. The ``docs-reference-current`` hook runs this script and fails when it rewrites one.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from model_store import Model, load_manifest

ROOT = Path(__file__).resolve().parents[1]
CARDS_URL = "https://github.com/davidamacey/OpenAudio/blob/main/models/cards"
METHODS = ("get", "post", "put", "patch", "delete")
# Section titles by the contract's tag, in page order; a tag not named here follows under its own name.
TAGS = {
    "recordings": "Recordings",
    "work": "Work on a recording (returns a job)",
    "labels": "Labels and transcripts",
    "speakers": "Speakers and identities",
    "collections": "Collections",
    "understanding": "Search, clips, quality, voice and questions",
    "jobs": "Jobs and exports",
    "system": "System, models and settings",
    "tool": "Tool API (/v1)",
}


def cell(text: str) -> str:
    """Keep braces, angle brackets and pipes literal in a Markdown table cell that is also parsed as MDX."""
    return re.sub(r"[|<>{}]", lambda match: f"&#{ord(match[0])};", text)


def size(total: int) -> str:
    if total >= 1e9:
        return f"{total / 1e9:.1f} GB"
    return f"{int(total / 1e6 + 0.5)} MB" if total >= 1e6 else "under 1 MB"


def _page(position: int, title: str, source: str, body: list[str]) -> str:
    head = [
        "---",
        f"sidebar_position: {position}",
        "---",
        "",
        f"# {title}",
        "",
        f"This page is generated from `{source}` by `scripts/docs_reference.py`. Do not edit it by hand.",
        "",
    ]
    return "\n".join(head + body) + "\n"


def render_routes(contract: dict) -> str:
    groups: dict[str, list[str]] = {tag: [] for tag in TAGS}
    for path, item in contract["paths"].items():
        for method in METHODS:
            if not (operation := item.get(method)):
                continue
            tag = (operation.get("tags") or ["system"])[0]
            text = operation.get("description") or operation.get("summary") or ""
            note = re.sub(r"\s+", " ", text.split("\n\n")[0]).strip()
            groups.setdefault(tag, []).append(f"| {method.upper()} | `{path}` | {cell(note)} |")
    header = ["", "| Method | Path | What it does |", "| --- | --- | --- |"]
    sections = [
        "\n".join([f"## {TAGS.get(tag, tag)}", *header, *rows])
        for tag, rows in groups.items()
        if rows
    ]
    body = [
        f"Every route of API version {contract['info']['version']}. Request and response fields are in the interactive",
        "reference of a running instance at `http://localhost:5474/docs`. See the [overview](./overview.md) for",
        "authentication, paging, errors and jobs.",
        "",
        "\n\n".join(sections),
    ]
    return _page(2, "Route table", "backend/openapi.json", body)


def render_models(models: list[Model]) -> str:
    rows = [
        f"| [{m.id}]({CARDS_URL}/{m.id}.md) | {m.task} | {cell(m.purpose)} | {size(m.size)} "
        f"| {cell(m.licence)} | {'yes' if m.gated else 'no'} | {m.runs_on} |"
        for m in models
    ]
    total = size(sum(m.size for m in models))
    body = [
        f"The default download is {total}. See [Download the models](../installation/download-models.md).",
        "",
        "Each model keeps its own licence. Some are non-commercial. Read the card before you use the output",
        "commercially.",
        "",
        "| Model (card) | Task | Used for | Size | Licence | Gated | Runs on |",
        "| --- | --- | --- | --- | --- | --- | --- |",
        *rows,
        "",
        "## Not in the store",
        "",
        "These ship inside the images or run elsewhere:",
        "",
        "| Model or tool | Used for | Licence | Runs on |",
        "| --- | --- | --- | --- |",
        "| Distill-MOS | Speech quality score | MIT | CPU, inside the GPU worker |",
        "| Olaf | Clip finding and duplicates (audio fingerprints) | AGPL-3.0 | CPU |",
        "| Praat (Parselmouth) | Voice measurements | GPL-3.0 | CPU |",
        '| Your language model (`TEXT_LLM_URL`) | "Read" questions | yours | your server |',
        "| Your OpenTranscribe server | Transcription, when configured | yours | your server |",
    ]
    return _page(1, "Models", "models/manifest.yaml", body)


def main(root: Path = ROOT) -> int:
    contract = json.loads((root / "backend/openapi.json").read_text(encoding="utf-8"))
    pages = {
        "api-reference/routes.md": render_routes(contract),
        "models/overview.md": render_models(load_manifest(root / "models/manifest.yaml")),
    }
    for name, text in pages.items():
        (root / "docs-site/docs" / name).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
