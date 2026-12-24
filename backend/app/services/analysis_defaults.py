"""Analysis defaults stored in `settings` under one key; upload and `/analyze` read them (BE L5)."""

from __future__ import annotations

from collections.abc import Collection

from sqlalchemy.orm import Session

from app.repositories import settings as repo
from app.schemas.recordings import EngineStep
from app.schemas.system import AnalysisSettings

KEY = "analysis"


def load(db: Session) -> AnalysisSettings:
    value = repo.get(db, KEY)
    return AnalysisSettings.model_validate(value) if value is not None else AnalysisSettings()


def on_engine(db: Session, offered: Collection[EngineStep]) -> frozenset[EngineStep]:
    """Of the steps the engine offers (`engine_steps.offered`), those the operator lets it do."""
    return frozenset(offered) - set(load(db).engine_steps_off) if offered else frozenset()


def save(db: Session, value: AnalysisSettings) -> AnalysisSettings:
    repo.upsert(db, KEY, value.model_dump(mode="json"))
    db.commit()
    return value
