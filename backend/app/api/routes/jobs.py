"""Jobs, exports and output downloads."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status
from fastapi.responses import FileResponse

from app.api.deps import Db, Store
from app.db.enums import JobKind, JobStatus, RequestedVia
from app.schemas.common import Limit, Page
from app.schemas.exports import ExportRequest
from app.schemas.jobs import Job
from app.services import exports, jobs

router = APIRouter(tags=["jobs"])


@router.get("/jobs")
def list_jobs(
    db: Db,
    status: JobStatus | None = None,
    recording: UUID | None = None,
    kind: JobKind | None = None,
    cursor: str | None = None,
    limit: Limit = 50,
) -> Page[Job]:
    return jobs.list_jobs(
        db, status=status, recording=recording, kind=kind, cursor=cursor, limit=limit
    )


@router.get("/jobs/{job_id}")
def get_job(db: Db, job_id: UUID) -> Job:
    return jobs.get_job(db, job_id)


@router.post("/jobs/{job_id}/cancel")
def cancel_job(db: Db, job_id: UUID) -> Job:
    return jobs.cancel_job(db, job_id)


@router.post("/jobs/{job_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_job(db: Db, job_id: UUID) -> Job:
    return jobs.retry_job(db, job_id)


@router.post("/exports", status_code=status.HTTP_202_ACCEPTED)
def create_export(db: Db, body: ExportRequest) -> Job:
    return exports.create_export(db, body, via=RequestedVia.ui)


@router.get(
    "/outputs/{output_id}/download",
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
def download_output(db: Db, store: Store, output_id: UUID) -> FileResponse:
    served = exports.output_file(db, store, output_id)
    return FileResponse(served.path, media_type=served.media_type, filename=served.filename)
