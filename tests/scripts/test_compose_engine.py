"""The audio engine in the compose files, as `docker compose config` renders them with made-up values. That
command only reads files: it needs no Docker daemon and starts nothing."""

from __future__ import annotations

import json
import os
import re
import subprocess
from functools import cache
from typing import Any

import pytest
from loading import ROOT

BASE = "docker-compose.yml"
DEV = f"{BASE}:docker-compose.override.yml"
PROD = f"{BASE}:docker-compose.prod.yml"
WEBUI = "docker-compose.openwebui.yml"
ONE_ENGINE = [BASE, DEV, PROD, f"{BASE}:{WEBUI}", f"{DEV}:{WEBUI}", f"{PROD}:{WEBUI}"]
SOUND = "docker-compose.engine-sound.yml"
# Where setup puts the file of the second engine: last.
TWO_ENGINES = [f"{files}:{SOUND}" for files in (BASE, DEV, PROD, f"{PROD}:{WEBUI}")]
EVERY_SET = [*ONE_ENGINE, *TWO_ENGINES]
SHOWN_FILE = "ot_engine_client_openaudio"
VALUES = {
    "POSTGRES_PASSWORD": "made-up",
    "REDIS_PASSWORD": "made-up",
    "OPENWEBUI_NETWORK": "made-up",
    "ENGINE_IMAGE": "example/ot-engine:1",
    "GPU_DEVICE_ID": "7",
}


def config(files: str, **changes: str | None) -> subprocess.CompletedProcess[str]:
    """`docker compose config` with VALUES and `changes` (None: not set) and nothing of this shell or .env."""
    env = {k: v for k, v in {**VALUES, **changes}.items() if v is not None}
    env |= {k: os.environ[k] for k in ("PATH", "HOME") if k in os.environ}
    command = ["docker", "compose", "--env-file", os.devnull, "--profile", "tools"]
    return subprocess.run(
        [*command, "config", "--format", "json"],
        cwd=ROOT,
        env={**env, "COMPOSE_FILE": files},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@cache
def rendered(files: str) -> dict[str, Any]:
    result = config(files)
    assert result.returncode == 0, result.stderr
    project: dict[str, Any] = json.loads(result.stdout)
    return project


def service(files: str, name: str) -> dict[str, Any]:
    found: dict[str, Any] = rendered(files)["services"][name]
    return found


def mounts(files: str, name: str) -> dict[str, dict[str, Any]]:
    return {m["target"]: m for m in service(files, name)["volumes"]}


def cards(of: dict[str, Any]) -> list[str]:
    reserved = of.get("deploy", {}).get("resources", {}).get("reservations", {})
    return [card for device in reserved.get("devices", []) for card in device["device_ids"]]


@pytest.mark.parametrize("files", EVERY_SET)
def test_every_set_of_files_is_valid_and_has_the_engine(files: str) -> None:
    assert {"ot-engine", "celery-engine-worker"} <= rendered(files)["services"].keys()
    engine = service(files, "ot-engine")
    assert engine["image"] == VALUES["ENGINE_IMAGE"] and "build" not in engine


@pytest.mark.parametrize("files", EVERY_SET)
def test_the_engine_has_no_more_rights_than_it_needs(files: str) -> None:
    engine = service(files, "ot-engine")
    assert engine["user"] == "1000:1000", "the owner of the media volume"
    assert engine["read_only"] is True
    assert engine["cap_drop"] == ["ALL"] and "cap_add" not in engine
    assert engine["security_opt"] == ["no-new-privileges:true"]
    assert "ports" not in engine and "privileged" not in engine
    target, options = engine["tmpfs"][0].split(":")
    assert (target.strip("/"), options) == ("tmp", "size=64m,noexec,nosuid,nodev")
    assert engine["stop_grace_period"] == "30s"
    check = engine["healthcheck"]
    assert check["test"] == ["CMD", "ot-engine", "healthcheck"]
    assert (check["interval"], check["timeout"], check["retries"]) == ("15s", "5s", 3)
    assert (check["start_period"], check["start_interval"]) == ("30s", "2s")


@pytest.mark.parametrize("files", EVERY_SET)
def test_the_engine_reads_the_library_and_cannot_write_it(files: str) -> None:
    found = mounts(files, "ot-engine")
    library = found["/scratch/openaudio"]
    assert (library["source"], library.get("read_only")) == ("media", True)
    assert found["/models/engine"].get("read_only") is True
    assert [t for t, m in found.items() if not m.get("read_only")] == ["/var/lib/ot-engine/spool"]
    env = service(files, "ot-engine")["environment"]
    assert env["OT_ENGINE__STACK__NAME"] == "openaudio"
    assert env["OT_ENGINE__SCRATCH__ROOT"] == "/scratch/openaudio"
    assert env["CUDA_CACHE_PATH"].startswith("/var/lib/ot-engine/spool/")
    # The app's names of the files are below the same volume (app/engine/source.py).
    assert service(files, "backend")["environment"]["MEDIA_DIR"] == "/data/media"


@pytest.mark.parametrize("files", ONE_ENGINE)
def test_the_secret_is_a_file_that_only_its_users_get(files: str) -> None:
    holders = {
        name: [s["source"] for s in of["secrets"]]
        for name, of in rendered(files)["services"].items()
        if of.get("secrets")
    }
    users = ("backend", "celery-cpu-worker", "celery-engine-worker", "ot-engine")
    assert holders == {name: [SHOWN_FILE] for name in users}
    assert rendered(files)["secrets"][SHOWN_FILE]["file"].endswith(f"/secrets/{SHOWN_FILE}")
    path = f"/run/secrets/{SHOWN_FILE}"
    engine = service(files, "ot-engine")
    assert engine["environment"]["OT_ENGINE__AUTH__INTERNAL_SECRET_FILE"] == path
    config_py = (ROOT / "backend/app/core/config.py").read_text(encoding="utf-8")
    assert f'engine_secret_file: Path = Path("{path}")' in config_py
    # In a file, never in the environment, which `docker inspect` shows.
    for name, of in rendered(files)["services"].items():
        named = [k for k in of.get("environment") or {} if re.search(r"ENGINE.*SECRET", k)]
        assert named in ([], ["OT_ENGINE__AUTH__INTERNAL_SECRET_FILE"]), name


@pytest.mark.parametrize("files", EVERY_SET)
def test_the_engine_worker_waits_in_threads_without_a_card(files: str) -> None:
    worker, api = service(files, "celery-engine-worker"), service(files, "backend")
    command = " ".join(worker["command"])
    assert "-Q engine " in command and "--pool=threads --concurrency=4" in command
    assert worker["image"] == api["image"] and cards(worker) == []
    assert mounts(files, "celery-engine-worker")["/data"]["source"] == "media"
    assert worker["environment"]["ENGINE_URL"] == "http://ot-engine:8711"


def test_nothing_waits_for_the_engine() -> None:
    """Uploads, playback and labels work without it."""
    waiting = [
        n for n, of in rendered(BASE)["services"].items() if "ot-engine" in of.get("depends_on", {})
    ]
    assert waiting == []


@pytest.mark.parametrize("files", ONE_ENGINE)
def test_the_card_is_the_operators_choice(files: str) -> None:
    """GPU_DEVICE_ID alone is the card of both, as in an .env from before there were two settings."""

    def chosen(**changes: str) -> dict[str, list[str]]:
        result = config(files, **changes)
        assert result.returncode == 0, result.stderr
        of_all = json.loads(result.stdout)["services"].items()
        return {name: cards(of) for name, of in of_all if cards(of)}

    one = {"celery-gpu-worker": ["7"], "ot-engine": ["7"], "engine-config": ["7"]}
    assert chosen() == chosen(ENGINE_GPU_DEVICE_ID="", LISTEN_GPU_DEVICE_ID="") == one
    assert chosen(LISTEN_GPU_DEVICE_ID="8") == one | {"celery-gpu-worker": ["8"]}
    both = chosen(ENGINE_GPU_DEVICE_ID="9", LISTEN_GPU_DEVICE_ID="8")
    assert both == {"celery-gpu-worker": ["8"], "ot-engine": ["9"], "engine-config": ["9"]}


RESERVED = "OT_ENGINE__GPU__RESERVED_EXTERNAL_MB"
LIMIT = "OT_ENGINE__GPU__VRAM_BUDGET_MB"


@pytest.mark.parametrize("files", EVERY_SET)
def test_the_limits_of_a_shared_card_are_set_together_or_neither(files: str) -> None:
    """One alone would let the worker take what the engine has planned with, or the engine leave out memory
    that nobody is held to."""

    def limits(**changes: str) -> tuple[str, str]:
        result = config(files, **changes)
        assert result.returncode == 0, result.stderr
        services = json.loads(result.stdout)["services"]
        worker = services["celery-gpu-worker"]["environment"]["GPU_MEMORY_LIMIT_GB"]
        return worker, services["ot-engine"]["environment"][RESERVED]

    neither = ("", "0")
    assert limits() == limits(GPU_MEMORY_LIMIT_GB="", ENGINE_RESERVED_EXTERNAL_MB="") == neither
    assert limits(GPU_MEMORY_LIMIT_GB="11", ENGINE_RESERVED_EXTERNAL_MB="11264") == ("11", "11264")
    for unset in (None, ""):
        alone = config(files, GPU_MEMORY_LIMIT_GB=unset, ENGINE_RESERVED_EXTERNAL_MB="11264")
        assert alone.returncode != 0 and "set it together with" in alone.stderr


@pytest.mark.parametrize("files", EVERY_SET)
def test_the_limit_of_the_engine_is_passed_only_when_set(files: str) -> None:
    """The engine does not start with an empty one. Setup asks it with the same limit."""

    def limits(**changes: str) -> set[str | None]:
        result = config(files, **changes)
        assert result.returncode == 0, result.stderr
        services = json.loads(result.stdout)["services"]
        engines = [s for s in services if s.startswith("ot-engine")] + ["engine-config"]
        return {services[name]["environment"].get(LIMIT) for name in engines}

    assert limits() == {None}
    assert limits(**{LIMIT: "15000"}) == {"15000"}


def test_setup_asks_the_engine_that_will_run() -> None:
    """Its answer is about the same stack, card, slots and models, and asking leaves nothing behind."""
    asked, engine = service(BASE, "engine-config"), service(BASE, "ot-engine")
    assert asked["environment"].items() <= engine["environment"].items()
    assert asked["environment"]["OT_ENGINE__STACK__NAME"] == "openaudio"
    assert asked["environment"]["OT_ENGINE__LIVE__MAX_STREAMS"] == "0"
    assert asked["entrypoint"] == ["ot-engine", "config"] and asked["profiles"] == ["tools"]
    assert mounts(BASE, "engine-config").keys() == {"/models/engine"}
    assert mounts(BASE, "engine-config")["/models/engine"].get("read_only") is True
    assert asked["image"] == engine["image"] and asked["user"] == engine["user"]


@pytest.mark.parametrize("files", EVERY_SET)
@pytest.mark.parametrize("unset", [None, ""])
def test_an_old_env_can_be_read_and_names_no_card_and_no_engine(
    files: str, unset: str | None
) -> None:
    """`stop`, `logs` and `db backup` render these files too; what starts the engine is asked for by
    `openaudio.sh start`."""
    result = config(files, GPU_DEVICE_ID=unset, ENGINE_IMAGE=unset)
    assert result.returncode == 0, result.stderr
    services = json.loads(result.stdout)["services"]
    assert cards(services["ot-engine"]) == cards(services["celery-gpu-worker"]) == ["none"]
    # RFC 6761: no such host can exist, so nobody can publish an image under this name.
    assert services["ot-engine"]["image"].split("/")[0].endswith(".invalid")


@pytest.mark.parametrize("files", EVERY_SET)
def test_live_sessions_are_off(files: str) -> None:
    env = service(files, "ot-engine")["environment"]
    live = {k: v for k, v in env.items() if k.startswith("OT_ENGINE__LIVE__")}
    assert live == {
        "OT_ENGINE__LIVE__MAX_STREAMS": "0",
        "OT_ENGINE__LIVE__MAX_REDECODE_SESSIONS__PARAKEET": "0",
        "OT_ENGINE__LIVE__MAX_REDECODE_SESSIONS__WHISPER": "0",
    }


@pytest.mark.parametrize("files", EVERY_SET)
def test_only_its_callers_reach_the_engine_and_it_reaches_nobody_else(files: str) -> None:
    project = rendered(files)
    assert list(project["services"]["ot-engine"]["networks"]) == ["engine"]
    assert project["networks"]["engine"]["internal"] is True
    there = {name for name, of in project["services"].items() if "engine" in of.get("networks", {})}
    engines = {name for name in project["services"] if name.startswith("ot-engine")}
    assert there == engines | {"backend", "celery-cpu-worker", "celery-engine-worker"}
    # The callers keep the database, Redis and what else they had.
    for name in there - engines:
        assert "default" in project["services"][name]["networks"], name
    # The tool that downloads the models has a way out.
    assert list(project["services"]["engine-models"]["networks"]) == ["default"]


@pytest.mark.parametrize("files", EVERY_SET)
def test_a_stopping_engine_worker_has_time_to_give_its_jobs_back(files: str) -> None:
    grace = service(files, "celery-engine-worker")["stop_grace_period"]
    # Longer than the longest wait for a row while it saves a result.
    lock_s = re.search(
        r"db_worker_lock_timeout_s: int = Field\(default=(\d+)",
        (ROOT / "backend/app/core/config.py").read_text(encoding="utf-8"),
    )
    assert lock_s is not None and grace == "1m30s" and int(lock_s[1]) < 90


# --- images of a second instance -------------------------------------------------------------------


def images(files: str, **changes: str | None) -> dict[str, str]:
    result = config(files, **changes)
    assert result.returncode == 0, result.stderr
    return {name: of["image"] for name, of in json.loads(result.stdout)["services"].items()}


LOCAL = [s for s in EVERY_SET if "prod" not in s]


@pytest.mark.parametrize("files", LOCAL)
def test_a_second_instance_builds_under_names_of_its_own(files: str) -> None:
    """A build that writes the first one's names would replace its images under it."""
    others = {"redis", "ot-engine", "ot-engine-sound", "engine-models", "engine-config"}
    first, second = images(files), images(files, COMPOSE_PROJECT_NAME="second")
    assert not set(first.values()) & {v for k, v in second.items() if k not in others}
    assert {k: v.replace("/second-", "/openaudio-") for k, v in second.items()} == {
        k: v if "/" in v or k in others else v.replace("openaudio-", "second-")
        for k, v in first.items()
    }


def test_the_first_instance_keeps_the_names_it_has() -> None:
    """Else an installation from before would have to build again."""
    names = ("backend", "celery-gpu-worker", "model-downloader", "frontend", "postgres")
    dev, base = images(DEV), images(BASE)
    assert [dev[n] for n in names] == [
        "openaudio-backend:dev",
        "openaudio-gpu:dev",
        "openaudio-gpu:dev",
        "openaudio-frontend:dev",
        "davidamacey/openaudio-postgres:latest",
    ]
    assert [base[n] for n in names] == [
        f"davidamacey/openaudio-{n}:latest"
        for n in ("backend", "gpu", "gpu", "frontend", "postgres")
    ]


@pytest.mark.parametrize("files", [s for s in EVERY_SET if "prod" in s])
def test_published_images_have_one_name_and_are_never_built(files: str) -> None:
    changes = {"IMAGE_TAG": "9.9.9"}
    first = images(files, **changes)
    assert first == images(files, **changes, COMPOSE_PROJECT_NAME="second")
    engine = ("ot-engine", "ot-engine-sound", "engine-models", "engine-config")
    own = {v for k, v in first.items() if k not in ("redis", *engine)}
    assert own == {
        f"davidamacey/openaudio-{n}:9.9.9" for n in ("backend", "gpu", "frontend", "postgres")
    }
    assert [n for n, of in rendered(files)["services"].items() if "build" in of] == []


def test_no_file_chooses_a_card_itself() -> None:
    """Card 0 of a shared machine may be anybody's."""
    patterns = ["docker-compose*.yml", "*.sh", ".env.example", "scripts/**/*.sh"]
    default = re.compile(
        r"GPU_DEVICE_ID(?::?-|=)\d|device_ids:.*\"\d|CUDA_VISIBLE_DEVICES[=:] *\"?\d"
    )
    named = [
        f"{path.relative_to(ROOT)}: {line.strip()}"
        for pattern in patterns
        for path in ROOT.glob(pattern)
        for line in path.read_text(encoding="utf-8").splitlines()
        # The usage text shows how a number is given.
        if default.search(line) and not line.strip().startswith("MODEL_STORE_DIR=/srv/models ")
    ]
    assert named == []


def test_the_model_tool_writes_the_store_and_has_no_card() -> None:
    tool = service(BASE, "engine-models")
    assert tool["entrypoint"] == ["ot-engine", "models"] and tool["profiles"] == ["tools"]
    assert mounts(BASE, "engine-models")["/models/engine"].get("read_only") is None
    assert mounts(BASE, "engine-models").keys() == {"/models/engine"}
    assert cards(tool) == [] and tool["user"] == service(BASE, "ot-engine")["user"]
