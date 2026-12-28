"""The engine of an OpenTranscribe stack instead of one of our own (docker-compose.engine-shared.yml): no engine and
no card of ours, the shared network and secret, and the recordings by the names that engine has for them."""

from __future__ import annotations

import json
import re
from pathlib import PurePosixPath
from typing import Any

import pytest
from loading import ROOT
from test_compose_engine import BASE, DEV, PROD, SHOWN_FILE, WEBUI, cards, config, mounts, rendered

SHARED = "docker-compose.engine-shared.yml"
# Setup adds the file last; a person may append the one for Open WebUI after it.
SHARED_SETS = [
    *(f"{files}:{SHARED}" for files in (BASE, DEV, PROD, f"{PROD}:{WEBUI}")),
    f"{PROD}:{SHARED}:{WEBUI}",
]
CALLERS = {"backend", "celery-cpu-worker", "celery-engine-worker"}
# What OpenTranscribe gives this client (`deploy/compose/engine-share-clients.tsv` there).
CLIENT_FOLDER = "/scratch/clients/openaudio"
CLIENT_PLACES = 4


def services(files: str, **changes: str | None) -> dict[str, Any]:
    result = config(files, **changes)
    assert result.returncode == 0, result.stderr
    found: dict[str, Any] = json.loads(result.stdout)["services"]
    return found


@pytest.mark.parametrize("files", SHARED_SETS)
def test_no_engine_and_no_model_tool_of_our_own_is_left(files: str) -> None:
    """Also under the `tools` profile, which `config` renders here."""
    found = services(files, GPU_DEVICE_ID="none", ENGINE_IMAGE=None)
    assert [name for name in found if "engine" in name] == ["celery-engine-worker"]
    assert [n for n, of in found.items() if "invalid" in of["image"]] == []
    assert {n: cards(of) for n, of in found.items() if cards(of)} == {"celery-gpu-worker": ["none"]}


@pytest.mark.parametrize("files", SHARED_SETS)
def test_its_callers_and_nobody_else_join_the_shared_network(files: str) -> None:
    project = rendered(files)
    network = project["networks"]["engine"]
    assert (network["name"], network["external"]) == ("ot-engine-shared", True)
    assert "internal" not in network, "it is OpenTranscribe's to define"
    joined = {n for n, of in project["services"].items() if "engine" in of.get("networks", {})}
    assert joined == CALLERS
    for name in joined:
        assert "default" in project["services"][name]["networks"], name


def test_the_shared_network_can_have_another_name() -> None:
    """That of a second OpenTranscribe stack, for a test."""
    result = config(f"{BASE}:{SHARED}", ENGINE_SHARED_NETWORK="other_engine_share")
    assert json.loads(result.stdout)["networks"]["engine"]["name"] == "other_engine_share"


@pytest.mark.parametrize("files", SHARED_SETS)
def test_the_callers_show_the_copy_of_opentranscribes_secret(files: str) -> None:
    project = rendered(files)
    held = {n: of["secrets"] for n, of in project["services"].items() if of.get("secrets")}
    assert held.keys() == CALLERS
    for secrets in held.values():
        assert [(s["source"], s["target"]) for s in secrets] == [
            (SHOWN_FILE, f"/run/secrets/{SHOWN_FILE}")
        ]
    file = project["secrets"][SHOWN_FILE]["file"]
    assert file == str(ROOT / f"secrets/{SHOWN_FILE}_shared"), "our own engine's secret is kept"


@pytest.mark.parametrize("files", SHARED_SETS)
def test_every_process_of_the_app_knows_the_same_engine(files: str) -> None:
    """A job is planned in one container and done in another."""
    found = rendered(files)["services"]
    of_the_app = {n for n, of in found.items() if "MEDIA_DIR" in (of.get("environment") or {})}
    assert len(of_the_app) == 7
    for name in of_the_app:
        env = found[name]["environment"]
        assert env["ENGINE_URL"] == "http://ot-engine:8711", name
        assert env["ENGINE_SHARED"] == "true", name
        assert env["ENGINE_FILES_ROOT"] == CLIENT_FOLDER, name


def test_our_own_layout_says_nothing_of_sharing() -> None:
    env = rendered(BASE)["services"]["backend"]["environment"]
    assert not {"ENGINE_SHARED", "ENGINE_FILES_ROOT"} & env.keys()


@pytest.mark.parametrize("files", [BASE, f"{BASE}:{SHARED}"])
def test_a_recording_has_the_name_the_engine_finds_it_by(files: str) -> None:
    """`app/engine/source.py` sends <files root>/media/<key>. Both engines have the whole volume there, so that
    must be the place of <media dir>/<key> on the volume."""
    api = rendered(files)["services"]["backend"]
    config_py = (ROOT / "backend/app/core/config.py").read_text(encoding="utf-8")
    default = re.search(r'engine_files_root: str = "([^"]+)"', config_py)
    assert default is not None
    root = api["environment"].get("ENGINE_FILES_ROOT", default[1])
    if files == BASE:
        assert mounts(files, "ot-engine")[root]["source"] == "media"
        assert "subpath" not in json.dumps(mounts(files, "ot-engine")[root])
    volume = mounts(files, "backend")["/data"]
    assert volume["source"] == "media"
    on_volume = PurePosixPath(api["environment"]["MEDIA_DIR"]).relative_to("/data")
    assert str(on_volume) == "media"
    # The volume OpenTranscribe mounts for this client by default.
    assert rendered(files)["volumes"]["media"]["name"] == "openaudio_media"


def test_no_more_jobs_are_sent_at_once_than_the_client_has_places() -> None:
    command = " ".join(rendered(f"{BASE}:{SHARED}")["services"]["celery-engine-worker"]["command"])
    at_once = re.search(r"--concurrency=(\d+)", command)
    assert at_once is not None and int(at_once[1]) <= CLIENT_PLACES
