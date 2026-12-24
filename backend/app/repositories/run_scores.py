"""SQL for the window scores of a run. The numbers are a file (`app.storage.scores`); this is its row."""

from __future__ import annotations

from dataclasses import asdict

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.enums import ModelTask
from app.db.models import AnalysisRun, RunScores
from app.storage.scores import StoredScores


def add(db: Session, run_id: int, stored: StoredScores) -> None:
    db.add(RunScores(run_id=run_id, **asdict(stored)))
    db.flush()


def move(db: Session, from_run: int, to_run: int) -> None:
    """pk_run_scores. Give the scores to a run made from them, before `analysis.make_current` retires the
    run that had them: the file then stays. An error when another job retired that run first."""
    db.execute(
        update(RunScores)
        .where(RunScores.run_id == from_run)
        .values(run_id=to_run)
        .returning(RunScores.run_id)
        .execution_options(synchronize_session=False)
    ).one()


def of_current(db: Session, recording_id: int, kind: ModelTask) -> StoredScores | None:
    """uq_analysis_runs_current, then pk_run_scores. None: no current run, or one without scores."""
    row = db.scalars(
        select(RunScores)
        .join(AnalysisRun, AnalysisRun.id == RunScores.run_id)
        .where(
            AnalysisRun.recording_id == recording_id,
            AnalysisRun.kind == kind,
            AnalysisRun.search_key == "",
            AnalysisRun.is_current,
        )
    ).one_or_none()
    if row is None:
        return None
    return StoredScores(
        labels=row.labels,
        window_s=row.window_s,
        rows=row.rows,
        encoding=row.encoding,
        storage_key=row.storage_key,
        sha256=row.sha256,
        size_bytes=row.size_bytes,
        top_k=row.top_k,
    )
