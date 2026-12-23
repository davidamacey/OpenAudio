"""The documentation site's generated pages: the route table and the model table."""

from __future__ import annotations

import dataclasses
import json
import shutil
from pathlib import Path

import pytest
from loading import ROOT, load_script

store_module = load_script("model_store.py")
docs = load_script("docs_reference.py")
MODELS = store_module.load_manifest(ROOT / "models/manifest.yaml")


def contract(paths: dict[str, object]) -> dict[str, object]:
    return {"info": {"version": "9.8.7"}, "paths": paths}


def test_the_route_table_groups_operations_by_tag_in_the_fixed_order() -> None:
    page = docs.render_routes(
        contract(
            {
                "/v1/x": {"post": {"tags": ["tool"], "summary": "Tool call"}},
                "/api/v1/recordings": {
                    "get": {"tags": ["recordings"], "summary": "List"},
                    "delete": {"tags": ["brand-new"], "summary": "Unknown tag"},
                },
                "/health": {"get": {"summary": "Health"}, "parameters": []},
            }
        )
    )

    assert page.startswith("---\nsidebar_position: 2\n---\n\n# Route table\n\n")
    assert "Every route of API version 9.8.7." in page
    assert "`backend/openapi.json` by `scripts/docs_reference.py`" in page
    headings = [line for line in page.splitlines() if line.startswith("## ")]
    assert headings == [
        "## Recordings",
        "## System, models and settings",
        "## Tool API (/v1)",
        "## brand-new",
    ]
    assert "| DELETE | `/api/v1/recordings` | Unknown tag |" in page
    assert "| GET | `/health` | Health |" in page
    assert page.endswith("| Unknown tag |\n")


def test_a_route_note_is_the_first_paragraph_on_one_line_with_mdx_characters_escaped() -> None:
    operation = {
        "summary": "Ignored",
        "description": "Takes {id}\n  as <a|b>.\n\nSecond paragraph.",
    }

    page = docs.render_routes(contract({"/a": {"get": operation}}))

    assert "| GET | `/a` | Takes &#123;id&#125; as &#60;a&#124;b&#62;. |" in page
    assert "Second paragraph" not in page


def sized(model_id: str, size: int, **changes: object):
    """An entry of the manifest with one file of ``size`` bytes."""
    file = store_module.File(path="w.bin", size=size, sha256="aa")
    snapshot = store_module.Snapshot(revision="r", ref="main", files=(file,))
    return dataclasses.replace(MODELS[0], id=model_id, snapshots=(snapshot,), **changes)


@pytest.mark.parametrize(
    ("size", "shown"),
    [
        (999_999, "under 1 MB"),
        (2_500_000, "3 MB"),
        (999_000_000, "999 MB"),
        (2_509_332_480, "2.5 GB"),
    ],
)
def test_a_model_row_states_its_size(size: int, shown: str) -> None:
    page = docs.render_models([sized("one", size)])

    assert f"| {shown} |" in page
    assert f"The default download is {shown}." in page


def test_the_model_table_has_a_row_per_entry_from_the_manifest_fields() -> None:
    entries = [
        sized("one", 1_000_000_000, task="vad", purpose="Finds <speech>", runs_on="CPU"),
        sized("two", 2_000_000_000, licence="A | B", gated=True, runs_on="data file"),
    ]

    page = docs.render_models(entries)

    card = "https://github.com/davidamacey/OpenAudio/blob/main/models/cards"
    assert (
        f"| [one]({card}/one.md) | vad | Finds &#60;speech&#62; | 1.0 GB | Apache-2.0 | no | CPU |"
        in page
    )
    assert f"| [two]({card}/two.md) | enhance | Noise removal | 2.0 GB | A &#124; B | yes |" in page
    assert "| data file |" in page
    assert "The default download is 3.0 GB." in page
    assert "`models/manifest.yaml` by `scripts/docs_reference.py`" in page


def test_main_writes_both_pages_from_the_repository_files(tmp_path: Path) -> None:
    for folder in ("backend", "models", "docs-site/docs/api-reference", "docs-site/docs/models"):
        (tmp_path / folder).mkdir(parents=True)
    shutil.copy(ROOT / "models/manifest.yaml", tmp_path / "models/manifest.yaml")
    (tmp_path / "backend/openapi.json").write_text(
        json.dumps(contract({"/only": {"get": {"summary": "Only"}}}))
    )

    assert docs.main(tmp_path) == 0

    routes = (tmp_path / "docs-site/docs/api-reference/routes.md").read_text()
    overview = (tmp_path / "docs-site/docs/models/overview.md").read_text()
    assert "| GET | `/only` | Only |" in routes
    assert all(f"| [{model.id}](" in overview for model in MODELS)
