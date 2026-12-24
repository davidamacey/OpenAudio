"""Readiness (bounded checks off the event loop, A15), model state, system state and settings."""

from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
import time
from threading import Lock
from typing import Literal

from kombu.exceptions import OperationalError
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core import redis_client
from app.core.celery import ENGINE_QUEUE
from app.core.config import Settings
from app.core.version import app_version
from app.db.session import get_engine
from app.ml import catalog
from app.repositories import system as repo
from app.schemas.recordings import EngineStep
from app.schemas.system import (
    AnalysisSettings,
    Check,
    CheckState,
    Disk,
    Gpu,
    ModelInfo,
    Readiness,
    SystemInfo,
    Worker,
)
from app.services import analysis_defaults, engine_models, engine_steps
from app.storage.base import Storage

log = logging.getLogger(__name__)
CHECK_TIMEOUT_S = 2.0
REQUIRED_QUEUES = frozenset({"cpu", "query"})
BROKER_ERRORS = (OperationalError, RedisError, OSError, TimeoutError)


def _check_db() -> Check:
    try:
        with get_engine().connect() as conn:
            repo.ping(conn)
        return Check(status="ok")
    except (SQLAlchemyError, OSError) as exc:
        return Check(status="fail", detail=f"database: {type(exc).__name__}")


def _check_redis(settings: Settings) -> Check:
    try:
        redis_client.get_redis(settings.redis_url).ping()
        return Check(status="ok")
    except (RedisError, OSError) as exc:
        return Check(status="fail", detail=f"redis: {type(exc).__name__}")


# How long one look at the workers is reused.
WORKERS_TTL_S = 5.0
_workers_lock = Lock()
_workers_seen: tuple[float, list[Worker]] | None = None


def _inspect_workers() -> list[Worker]:
    from app.core.celery import celery_app, worker_queues

    queues = worker_queues(timeout=1.0)
    active = celery_app.control.inspect(timeout=1.0).active() or {}
    return [
        Worker(name=name, queues=qs, active=len(active.get(name, [])))
        for name, qs in sorted(queues.items())
    ]


def forget_workers() -> None:
    global _workers_seen
    _workers_seen = None


def workers() -> list[Worker]:
    """Celery workers answering within one second (one broadcast, not one call per worker).

    One inspection at a time: a broadcast holds a broker connection while it takes a second one to
    publish, so enough of them at once empty the pool and all wait for ever.
    """
    global _workers_seen
    with _workers_lock:
        if _workers_seen is None or time.monotonic() - _workers_seen[0] >= WORKERS_TTL_S:
            found = _inspect_workers()
            _workers_seen = (time.monotonic(), found)
        return _workers_seen[1]


def _check_workers(settings: Settings) -> Check:
    try:
        found = workers()
    except BROKER_ERRORS as exc:
        return Check(status="fail", detail=f"workers: {type(exc).__name__}")
    queues = {q for w in found for q in w.queues}
    # Without a worker there, an analysis would wait for ever, and the steps after it.
    required = REQUIRED_QUEUES | ({ENGINE_QUEUE} if settings.engine_url else set())
    missing = required - queues
    if missing:
        return Check(status="fail", detail=f"no worker for queue {', '.join(sorted(missing))}")
    if "gpu" not in queues:
        # A machine without a GPU is ready; what needs one stays unavailable.
        return Check(status="degraded", detail="degraded: no worker for queue gpu")
    return Check(status="ok")


def _check_engine(settings: Settings) -> Check:
    """Never a failure: this app serves without the engine and without some of its models. What needs them
    says why it is off."""
    if not settings.engine_url:
        return Check(status="ok", detail="not deployed: ENGINE_URL is empty")
    if not settings.has_engine:
        return Check(
            status="degraded",
            detail="not deployed on this install (no GPU): its analysis steps are skipped",
        )
    problem = engine_steps.problem()
    if problem is not None:
        return Check(status="degraded", detail=f"degraded: engine not reachable: {problem}")
    lacking = engine_models.problem(_steps_in_use())
    return (
        Check(status="degraded", detail=f"degraded: {lacking}") if lacking else Check(status="ok")
    )


def _steps_in_use() -> frozenset[EngineStep]:
    try:
        with Session(get_engine()) as db:
            return analysis_defaults.steps_in_use(db)
    except (SQLAlchemyError, OSError):
        return frozenset()  # the database has a check of its own


def _check_storage(settings: Settings, store: Storage) -> Check:
    try:
        settings.media_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=settings.media_dir, prefix=".ready-"):
            pass
        return Check(status="ok")
    except OSError as exc:
        return Check(status="fail", detail=f"storage: {exc.strerror or type(exc).__name__}")


def readiness(settings: Settings, store: Storage) -> Readiness:
    """`fail` (503) only when the app cannot do its own work: uploads, playback, labels, exports. `degraded`
    (200) when it does, and some analysis would be skipped, wait or fail."""
    checks = {
        "database": _check_db(),
        "redis": _check_redis(settings),
        "workers": _check_workers(settings),
        "storage": _check_storage(settings, store),
        "engine": _check_engine(settings),
    }
    found = {c.status for c in checks.values()}
    worst: CheckState = "fail" if "fail" in found else "degraded" if "degraded" in found else "ok"
    return Readiness(status=worst, checks=checks)


ModelState = Literal["absent", "idle", "loading", "loaded"]


def _state(present: bool, published: dict[str, object] | None) -> ModelState:
    if not present:
        return "absent"
    state = (published or {}).get("state")
    if state == "loading":
        return "loading"
    if state == "loaded":
        return "loaded"
    return "idle"


def models(settings: Settings) -> list[ModelInfo]:
    states = catalog.read_states(settings)
    out = []
    for spec in catalog.SPECS:
        present = spec.present(settings)
        revision = None
        if present and spec.device != "remote":
            try:
                revision = spec.runner(settings).revision
            except OSError:
                revision = None
        out.append(
            ModelInfo(
                key=spec.key,
                task=spec.task,
                revision=revision,
                state=_state(present, states.get(spec.key)),
                vram_gb=spec.vram_gb,
                licence=spec.licence,
            )
        )
    return out


def gpus() -> list[Gpu]:
    """nvidia-smi when this container has it; the GPU worker's view is in /v1/status."""
    exe = shutil.which("nvidia-smi")
    if exe is None:
        return []
    try:
        proc = subprocess.run(
            [
                exe,
                "--query-gpu=index,name,memory.total,memory.used",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=CHECK_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return []
    out = []
    for line in proc.stdout.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 4 and parts[0].isdigit():
            out.append(
                Gpu(
                    index=int(parts[0]),
                    name=parts[1],
                    memory_total_mb=int(parts[2]),
                    memory_used_mb=int(parts[3]),
                )
            )
    return out


def system_info(settings: Settings) -> SystemInfo:
    disks = []
    for path in (settings.media_dir, settings.scratch_dir):
        try:
            usage = shutil.disk_usage(path)
            disks.append(Disk(path=str(path), free_bytes=usage.free, total_bytes=usage.total))
        except OSError:
            continue
    try:
        found = workers()
    except BROKER_ERRORS:
        log.warning("could not list workers")
        found = []
    return SystemInfo(version=app_version(), gpus=gpus(), workers=found, disks=disks)


def analysis_settings(db: Session) -> AnalysisSettings:
    return analysis_defaults.load(db)


def save_analysis_settings(db: Session, body: AnalysisSettings) -> AnalysisSettings:
    return analysis_defaults.save(db, body)
