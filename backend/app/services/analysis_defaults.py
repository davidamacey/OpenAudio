"""Analysis defaults stored in `settings` under one key; upload and `/analyze` read them (BE L5)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.enums import JobKind
from app.repositories import jobs as jobs_repo
from app.repositories import settings as repo
from app.schemas.recordings import EngineStep
from app.schemas.system import AnalysisSettings
from app.services import engine_steps

KEY = "analysis"


def load(db: Session) -> AnalysisSettings:
    value = repo.get(db, KEY)
    return AnalysisSettings.model_validate(value) if value is not None else AnalysisSettings()


def switched_off(db: Session) -> frozenset[EngineStep]:
    """Of the steps that are the engine's, those the operator keeps off. They run nowhere."""
    on_engine = engine_steps.on_engine()
    return on_engine & set(load(db).engine_steps_off) if on_engine else frozenset()


def steps_in_use(db: Session) -> frozenset[EngineStep]:
    """The engine's steps that the saved settings or a recent request ask for, without those kept off."""
    saved = load(db)
    wanted: set[str] = set(saved.steps)
    for params in jobs_repo.recent_params(db, JobKind.understand):
        wanted.update(params["steps"])
    return (engine_steps.on_engine() & wanted) - set(saved.engine_steps_off)


def save(db: Session, value: AnalysisSettings) -> AnalysisSettings:
    repo.upsert(db, KEY, value.model_dump(mode="json"))
    db.commit()
    return value
