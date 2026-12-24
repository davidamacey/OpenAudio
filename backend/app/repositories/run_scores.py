"""SQL for the window scores of a run. The numbers are a file (`app.storage.scores`); this is its row."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Final

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.enums import ModelTask
from app.db.models import AnalysisRun, RunScores
from app.repositories.analysis import SlotOutcome
from app.storage.scores import StoredScores

# In the params of a run whose events a person kept at another threshold: this server found them in stored scores,
# by the rule the engine declared. `approximate` in the API: they are not the engine's own analysis.
RETHRESHOLD: Final = "rethreshold"


@dataclass(frozen=True)
class CurrentRun:
    """The current run of a kind, with what a run made from its scores takes over."""

    id: int
    model_version_id: int | None
    params: dict[str, Any]
    outcome: SlotOutcome | None  # None: a Python step made it
    engine_version: str | None
    scores: StoredScores | None

    @property
    def approximate(self) -> bool:
        return self.params.get(RETHRESHOLD) is True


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


def current(db: Session, recording_id: int, kind: ModelTask) -> CurrentRun | None:
    """uq_analysis_runs_current, then pk_run_scores: one query, so both are of the same run, and as the
    database has them now."""
    found = db.execute(
        select(AnalysisRun, RunScores)
        .outerjoin(RunScores, RunScores.run_id == AnalysisRun.id)
        .where(
            AnalysisRun.recording_id == recording_id,
            AnalysisRun.kind == kind,
            AnalysisRun.search_key == "",
            AnalysisRun.is_current,
        )
        .execution_options(populate_existing=True)
    ).one_or_none()
    if found is None:
        return None
    run, row = found
    outcome = None
    if run.slot is not None and run.slot_state is not None:
        outcome = SlotOutcome(run.slot, run.slot_state, run.slot_reason)
    return CurrentRun(
        id=run.id,
        model_version_id=run.model_version_id,
        params=dict(run.params),
        outcome=outcome,
        engine_version=run.engine_version,
        scores=_stored(row) if row is not None else None,
    )


def of_current(db: Session, recording_id: int, kind: ModelTask) -> StoredScores | None:
    """None: no current run, or one without scores."""
    run = current(db, recording_id, kind)
    return run.scores if run is not None else None


def _stored(row: RunScores) -> StoredScores:
    return StoredScores(
        labels=row.labels,
        window_s=row.window_s,
        rows=row.rows,
        encoding=row.encoding,
        storage_key=row.storage_key,
        sha256=row.sha256,
        size_bytes=row.size_bytes,
        top_k=row.top_k,
        declared=row.declared,
    )
