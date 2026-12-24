"""The second audio engine in the compose files (docker-compose.engine-sound.yml): on a card, with working files
and a secret of its own, and the first engine without what this one does."""

from __future__ import annotations

import json
from typing import Any

import pytest
from test_compose_engine import BASE, PROD, SOUND, TWO_ENGINES, cards, config, mounts, service

MAIN_SECRET, SOUND_SECRET = "ot_engine_client_openaudio", "ot_engine_client_openaudio_sound"
ROLES = "OT_ENGINE__SERVER__ROLES"


def services(files: str, **changes: str | None) -> dict[str, Any]:
    result = config(files, **changes)
    assert result.returncode == 0, result.stderr
    found: dict[str, Any] = json.loads(result.stdout)["services"]
    return found


@pytest.mark.parametrize("files", TWO_ENGINES)
def test_each_engine_has_one_card_of_its_own(files: str) -> None:
    found = services(files, ENGINE_SOUND_GPU_DEVICE_ID="8")
    assert (cards(found["ot-engine"]), cards(found["ot-engine-sound"])) == (["7"], ["8"])
    unset = services(files, ENGINE_SOUND_GPU_DEVICE_ID=None)
    assert cards(unset["ot-engine-sound"]) == ["none"], "`stop` and `logs` render it too"


@pytest.mark.parametrize("files", TWO_ENGINES)
def test_each_engine_has_its_own_secret_only(files: str) -> None:
    """The first one's secret would let the second act as this app towards it."""
    found = services(files)
    held = {
        name: sorted(s["source"] for s in of["secrets"])
        for name, of in found.items()
        if of.get("secrets")
    }
    both = [MAIN_SECRET, SOUND_SECRET]
    assert held == {
        "ot-engine": [MAIN_SECRET],
        "ot-engine-sound": [SOUND_SECRET],
        "backend": both,
        "celery-engine-worker": both,
        "celery-cpu-worker": [MAIN_SECRET],
    }
    shown = found["ot-engine-sound"]["environment"]["OT_ENGINE__AUTH__INTERNAL_SECRET_FILE"]
    assert shown == f"/run/secrets/{SOUND_SECRET}"
    for name in ("backend", "celery-engine-worker"):
        env = found[name]["environment"]
        assert env["ENGINE_SOUND_URL"] == "http://ot-engine-sound:8711"
        assert env["ENGINE_SOUND_SECRET_FILE"] == f"/run/secrets/{SOUND_SECRET}"
        assert env["ENGINE_URL"] == "http://ot-engine:8711"


@pytest.mark.parametrize("files", TWO_ENGINES)
def test_the_working_files_are_its_own_and_the_library_is_only_read(files: str) -> None:
    main, sound = mounts(files, "ot-engine"), mounts(files, "ot-engine-sound")
    spool = "/var/lib/ot-engine/spool"
    assert (main[spool]["source"], sound[spool]["source"]) == ("engine_spool", "engine_sound_spool")
    assert sound.keys() == main.keys()
    for target in main.keys() - {spool}:
        assert sound[target] == main[target] and sound[target]["read_only"] is True


@pytest.mark.parametrize("files", TWO_ENGINES)
def test_the_two_share_the_work_and_no_part_is_left_out(files: str) -> None:
    def roles(name: str) -> set[str]:
        return set(json.loads(service(files, name)["environment"][ROLES]))

    # `server.roles` of the engine, but `all`.
    assert roles("ot-engine") | roles("ot-engine-sound") == {
        "asr",
        "diarization",
        "text",
        "analysis",
        "sound",
    }
    assert not roles("ot-engine") & roles("ot-engine-sound")
    assert roles("engine-config") == roles("ot-engine"), "setup asks what the first will need"
    assert ROLES not in service(BASE, "ot-engine")["environment"], "one engine does everything"


@pytest.mark.parametrize("files", TWO_ENGINES)
def test_the_second_is_as_confined_as_the_first(files: str) -> None:
    main, sound = service(files, "ot-engine"), service(files, "ot-engine-sound")
    own = {"container_name", "environment", "volumes", "secrets", "deploy"}
    assert {k: v for k, v in sound.items() if k not in own} == {
        k: v for k, v in main.items() if k not in own
    }
    assert list(sound["networks"]) == ["engine"] and "ports" not in sound


def test_nothing_is_reserved_for_voxtral_on_its_card() -> None:
    found = services(
        f"{PROD}:{SOUND}", GPU_MEMORY_LIMIT_GB="11", ENGINE_RESERVED_EXTERNAL_MB="11264"
    )
    reserved = "OT_ENGINE__GPU__RESERVED_EXTERNAL_MB"
    assert found["ot-engine"]["environment"][reserved] == "11264"
    assert found["ot-engine-sound"]["environment"][reserved] == "0"


def test_a_second_instance_has_its_own() -> None:
    result = config(f"{PROD}:{SOUND}", COMPOSE_PROJECT_NAME="second")
    project = json.loads(result.stdout)
    assert project["services"]["ot-engine-sound"]["container_name"] == "second-ot-engine-sound"
    assert project["volumes"]["engine_sound_spool"]["name"] == "second_engine_sound_spool"
