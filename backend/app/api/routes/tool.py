"""`/v1`: the tool surface for chat tools. Bearer token when API_TOKEN is set (plan 3.5)."""

from __future__ import annotations

import email.message
import json
from typing import Annotated, Any, get_args
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from app.api.deps import Config, Db, Store, require_token
from app.core.errors import Invalid, NotFound, UnsupportedMediaType
from app.schemas.common import ErrorBody
from app.schemas.tool import (
    OperationId,
    Operations,
    StatusFeed,
    ToolJob,
    ToolJobAccepted,
    ToolJobRequest,
    ToolUpload,
)
from app.schemas.understanding import MAX_SEARCH_LIMIT, ToolSearchResults
from app.services import exports, search, tool

router = APIRouter(prefix="/v1", tags=["tool"], dependencies=[Depends(require_token)])

_MULTIPART_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["file", "operation"],
    "properties": {
        "file": {"type": "string", "format": "binary"},
        "operation": {"type": "string"},
        "params": {"type": "string", "description": "a JSON object"},
        "wait_s": {"type": "number"},
    },
}
_SUBMIT_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "application/json": {"schema": ToolJobRequest.model_json_schema()},
            "multipart/form-data": {"schema": _MULTIPART_SCHEMA},
        },
    }
}


def _first_error(exc: ValidationError) -> str:
    err = exc.errors()[0]
    where = ".".join(str(p) for p in err.get("loc", ()))
    return f"{where}: {err.get('msg')}" if where else str(err.get("msg"))


def _known_operation(operation: object) -> None:
    """An unknown operation is 404 (it names a resource that does not exist), not a bad field."""
    if isinstance(operation, str) and operation not in get_args(OperationId):
        raise NotFound(f"unknown operation {operation!r}", code="unknown_operation")


def _media_type(request: Request) -> str:
    """JSON (`application/json`, `application/*+json`) or multipart; anything else is 415. FastAPI
    parses a JSON body by the same rule and never without a Content-Type, so a page cannot send
    `text/plain` (no CORS preflight) and have it read as JSON."""
    message = email.message.Message()
    message["content-type"] = request.headers.get("content-type", "")
    media_type = message.get_content_type()
    maintype, subtype = message.get_content_maintype(), message.get_content_subtype()
    if media_type == "multipart/form-data":
        return media_type
    if maintype == "application" and (subtype == "json" or subtype.endswith("+json")):
        return "application/json"
    raise UnsupportedMediaType(
        "send the job as application/json or multipart/form-data", code="unsupported_media_type"
    )


async def _read_json(request: Request) -> ToolJobRequest:
    try:
        raw = json.loads(await request.body() or b"{}")
    except json.JSONDecodeError as exc:
        raise Invalid("the body is not JSON", code="bad_params") from exc
    if isinstance(raw, dict):
        _known_operation(raw.get("operation"))
    try:
        return ToolJobRequest.model_validate(raw)
    except ValidationError as exc:
        raise Invalid(_first_error(exc), code="bad_params") from exc


async def _read_multipart(request: Request) -> tuple[ToolUpload, UploadFile]:
    form = await request.form(max_files=1, max_fields=8)
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        raise Invalid("a multipart submission needs a file field", code="bad_params")
    _known_operation(form.get("operation"))
    try:
        params = json.loads(str(form.get("params") or "{}"))
        body = ToolUpload.model_validate(
            {
                "operation": form.get("operation"),
                "params": params,
                "wait_s": form.get("wait_s") or 0,
            }
        )
    except json.JSONDecodeError as exc:
        raise Invalid("params must be a JSON object", code="bad_params") from exc
    except ValidationError as exc:
        raise Invalid(_first_error(exc), code="bad_params") from exc
    return body, upload


@router.get("/operations")
def operations(settings: Config) -> Operations:
    """What this server can do for a chat tool: each operation, its parameters and whether its
    models are in the store."""
    return tool.operations(settings)


@router.get("/status")
def status_feed(settings: Config) -> StatusFeed:
    """Load state of every model (open_speakers' /v1/status shape, kind audio-processing)."""
    return tool.status_feed(settings)


@router.post(
    "/jobs",
    status_code=202,
    responses={
        200: {"model": ToolJob},
        202: {"model": ToolJobAccepted},
        415: {"model": ErrorBody, "description": "The body is neither JSON nor multipart"},
    },
    openapi_extra=_SUBMIT_BODY,
)
async def submit_job(
    request: Request, db: Db, settings: Config, store: Store, response: Response
) -> ToolJobAccepted | ToolJob:
    media_type = _media_type(request)
    if media_type == "multipart/form-data":
        form_body, upload = await _read_multipart(request)
        accepted = await run_in_threadpool(
            tool.submit_upload, db, store, settings, form_body, upload.file, upload.filename
        )
        wait_s = form_body.wait_s
    else:
        json_body = await _read_json(request)
        accepted = await run_in_threadpool(tool.submit, db, settings, json_body)
        wait_s = json_body.wait_s
    finished = await tool.wait_for(db, settings, accepted.job_id, wait_s)
    if finished is not None:
        response.status_code = 200
        return finished
    return accepted


@router.get("/search", responses={503: {"description": "The search model did not answer"}})
async def search_audio(
    db: Db,
    settings: Config,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    limit: Annotated[int, Query(ge=1, le=MAX_SEARCH_LIMIT)] = 10,
) -> ToolSearchResults:
    """Recordings and time ranges that sound like a description, with a link to each."""
    vector = await run_in_threadpool(search.embed_query, settings, q.strip())
    found = await run_in_threadpool(lambda: search.search(db, vector, collection=None, limit=limit))
    return search.for_tool(found, settings)


@router.get("/jobs/{job_id}")
def job_status(db: Db, settings: Config, job_id: UUID) -> ToolJob:
    return tool.status(db, settings, job_id)


@router.get(
    "/outputs/{output_id}",
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
def output(db: Db, store: Store, output_id: UUID) -> FileResponse:
    served = exports.output_file(db, store, output_id)
    return FileResponse(served.path, media_type=served.media_type, filename=served.filename)
