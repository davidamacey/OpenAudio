"""The FastAPI application: routers, CORS and one error shape `{"detail", "code"}`."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import (
    collections,
    jobs,
    labels,
    recordings,
    speakers,
    system,
    tool,
    work,
)
from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.common import ErrorBody

API_PREFIX = "/api/v1"
ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    code: {"model": ErrorBody} for code in (400, 404, 409, 413, 422, 503)
}


VERSION_FILE = Path(__file__).resolve().parents[3] / "VERSION"


def app_version() -> str:
    """The release version, from the repository's VERSION file (copied into the image)."""
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


def _error(
    status: int, detail: str, code: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse({"detail": detail, "code": code}, status_code=status, headers=headers)


def _install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return _error(exc.status, exc.detail, exc.code)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        err = exc.errors()[0] if exc.errors() else {"msg": "invalid request", "loc": ()}
        where = ".".join(str(p) for p in err.get("loc", ()) if p != "body")
        detail = f"{where}: {err['msg']}" if where else str(err["msg"])
        return _error(422, detail, "validation_error")

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _error(exc.status_code, str(exc.detail), f"http_{exc.status_code}")

    @app.exception_handler(PoolTimeout)
    async def _pool(_: Request, __: PoolTimeout) -> JSONResponse:
        return _error(503, "the database is busy; retry shortly", "busy", {"Retry-After": "2"})


def create_app(
    settings: Settings,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
) -> FastAPI:
    app = FastAPI(
        title="OpenAudio",
        version=app_version(),
        description="Upload, clean, separate, analyse and label audio; a /v1 tool surface for chat tools.",
        lifespan=lifespan,
        responses=ERROR_RESPONSES,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Range", "Accept-Ranges", "Content-Length"],
    )
    _install_error_handlers(app)
    app.include_router(system.health_router)
    for module in (recordings, work, labels, speakers, collections, jobs, system):
        app.include_router(module.router, prefix=API_PREFIX)
    app.include_router(tool.router)
    return app
