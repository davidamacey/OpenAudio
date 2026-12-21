"""The FastAPI application: routers, CORS and one error shape `{"detail", "code"}`."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.routes import (
    collections,
    jobs,
    labels,
    recordings,
    speakers,
    system,
    tool,
    understanding,
    work,
)
from app.core.config import Settings
from app.core.errors import AppError
from app.core.version import app_version
from app.schemas.common import ErrorBody

API_PREFIX = "/api/v1"
ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    code: {"model": ErrorBody} for code in (400, 404, 409, 413, 422, 503)
}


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


class UploadLimit:
    """Refuse a request body over MAX_UPLOAD_MB from its Content-Length, before anything reads it
    (FastAPI parses forms before route dependencies run). The copy also counts bytes, for bodies
    sent without a length."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes + 1024 * 1024  # room for the multipart envelope

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            length = dict(scope["headers"]).get(b"content-length", b"")
            if length.isdigit() and int(length) > self.max_bytes:
                response = _error(413, "the upload is larger than MAX_UPLOAD_MB", "too_large")
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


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
    # Added first so CORS (added last, outermost) also wraps its 413 answers.
    app.add_middleware(UploadLimit, max_bytes=settings.max_upload_bytes)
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
    for module in (recordings, work, understanding, labels, speakers, collections, jobs, system):
        app.include_router(module.router, prefix=API_PREFIX)
    app.include_router(tool.router)
    return app
