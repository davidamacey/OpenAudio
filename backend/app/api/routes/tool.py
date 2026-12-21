"""`/v1`: the tool surface for chat tools. Bearer token when API_TOKEN is set (plan 3.5)."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from app.api.deps import Config, Db, Store, bounded_upload, require_token
from app.core.errors import Invalid
from app.schemas.tool import Operations, ToolJob, ToolJobAccepted, ToolJobRequest, ToolUpload
from app.services import tool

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


async def _read_json(request: Request) -> ToolJobRequest:
    try:
        return ToolJobRequest.model_validate_json(await request.body())
    except ValidationError as exc:
        raise Invalid(_first_error(exc), code="bad_params") from exc


async def _read_multipart(request: Request) -> tuple[ToolUpload, UploadFile]:
    form = await request.form(max_files=1, max_fields=8)
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        raise Invalid("a multipart submission needs a file field", code="bad_params")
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
def operations(db: Db) -> Operations:
    return tool.operations(db)


@router.post(
    "/jobs",
    status_code=202,
    responses={200: {"model": ToolJob}, 202: {"model": ToolJobAccepted}},
    openapi_extra=_SUBMIT_BODY,
    dependencies=[Depends(bounded_upload)],
)
async def submit_job(
    request: Request, db: Db, settings: Config, store: Store, response: Response
) -> ToolJobAccepted | ToolJob:
    if request.headers.get("content-type", "").startswith("multipart/form-data"):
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


@router.get("/jobs/{job_id}")
def job_status(db: Db, settings: Config, job_id: UUID) -> ToolJob:
    return tool.status(db, settings, job_id)


@router.get(
    "/outputs/{output_id}",
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
def output(db: Db, store: Store, output_id: UUID) -> FileResponse:
    served = tool.output_file(db, store, output_id)
    return FileResponse(served.path, media_type=served.media_type, filename=served.filename)
