"""The one place that maps database rows to wire models (internal keys become public ids)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.enums import JobStatus
from app.db.models import Job, JobOutput, Recording
from app.repositories import jobs as jobs_repo
from app.repositories import matches as matches_repo
from app.repositories import quality as quality_repo
from app.repositories import recordings as rec_repo
from app.schemas import jobs as wire_jobs
from app.schemas import recordings as wire_rec
from app.services.sound_tools import made_by


def recordings(db: Session, rows: Sequence[Recording]) -> list[wire_rec.Recording]:
    ids = [r.id for r in rows]
    collections = rec_repo.collection_public_ids(db, ids)
    analyses = rec_repo.current_analyses(db, ids)
    parents = rec_repo.parent_public_ids(db, [r.parent_id for r in rows if r.parent_id])
    duplicates = matches_repo.duplicate_counts(db, ids)
    mos = quality_repo.speech_mos(db, ids)
    runs = rec_repo.making_runs(db, [r.derived_by_run_id for r in rows if r.derived_by_run_id])
    return [
        wire_rec.Recording(
            id=r.public_id,
            parent_id=parents.get(r.parent_id) if r.parent_id else None,
            derivation=r.derivation,
            name=r.name,
            original_filename=r.original_filename,
            origin=r.origin,
            status=r.status,
            error=r.error,
            duration_s=r.duration_s,
            sample_rate=r.sample_rate,
            channels=r.channels,
            size_bytes=r.size_bytes,
            container=r.container,
            codec=r.codec,
            collection_ids=collections.get(r.id, []),
            analyses=analyses.get(r.id, []),
            duplicate_count=duplicates.get(r.id, 0),
            speech_mos=round(m, 2) if (m := mos.get(r.id)) is not None else None,
            made_by=made_by(run) if (run := runs.get(r.derived_by_run_id or 0)) else None,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


def recording(db: Session, row: Recording) -> wire_rec.Recording:
    return recordings(db, [row])[0]


def output(row: JobOutput, recording_public: Mapping[int, UUID]) -> wire_jobs.Output:
    rec = recording_public.get(row.recording_id) if row.recording_id else None
    return wire_jobs.Output(
        id=row.public_id,
        name=row.name,
        kind=row.kind,
        format=row.format,
        media_type=row.media_type,
        size_bytes=row.size_bytes,
        recording_id=rec,
        download_url=f"/api/v1/outputs/{row.public_id}/download",
    )


def _waiting(job: Job) -> str | None:
    """What a job waits for, as `engine_job` noted it: queued here, or running, which is in the engine."""
    waits = job.status in (JobStatus.queued, JobStatus.running)
    why = job.params.get("waiting_for") if waits else None
    return f"Waiting for the audio engine: {why}" if why else None


def jobs(db: Session, rows: Sequence[Job]) -> list[wire_jobs.Job]:
    ids = [j.id for j in rows]
    steps = jobs_repo.children_of(db, ids)
    outputs = jobs_repo.outputs_of(db, ids)
    all_steps = [s for group in steps.values() for s in group]
    rec_ids = [j.recording_id for j in [*rows, *all_steps] if j.recording_id]
    rec_ids += [o.recording_id for group in outputs.values() for o in group if o.recording_id]
    recs, colls, parents = jobs_repo.public_ids(
        db,
        recording_ids=rec_ids,
        collection_ids=[j.collection_id for j in rows if j.collection_id],
        job_ids=[j.parent_job_id for j in rows if j.parent_job_id],
    )
    out: list[wire_jobs.Job] = []
    for j in rows:
        out.append(
            wire_jobs.Job(
                id=j.public_id,
                kind=j.kind,
                status=j.status,
                progress=j.progress,
                recording_id=recs.get(j.recording_id) if j.recording_id else None,
                collection_id=colls.get(j.collection_id) if j.collection_id else None,
                parent_id=parents.get(j.parent_job_id) if j.parent_job_id else None,
                params=j.params,
                result=j.result,
                summary=j.summary,
                error=j.error,
                waiting=_waiting(j),
                requested_via=j.requested_via,
                created_at=j.created_at,
                started_at=j.started_at,
                finished_at=j.finished_at,
                steps=[
                    wire_jobs.JobStep(
                        id=s.public_id,
                        kind=s.kind,
                        status=s.status,
                        progress=s.progress,
                        recording_id=recs.get(s.recording_id) if s.recording_id else None,
                        error=s.error,
                        waiting=_waiting(s),
                    )
                    for s in steps.get(j.id, [])
                ],
                outputs=[output(o, recs) for o in outputs.get(j.id, [])],
            )
        )
    return out


def job(db: Session, row: Job) -> wire_jobs.Job:
    return jobs(db, [row])[0]
