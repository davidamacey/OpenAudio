"""Analysis defaults stored in `settings` under one key; upload and `/analyze` read them (BE L5)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.repositories import settings as repo
from app.schemas.system import AnalysisSettings

KEY = "analysis"


def load(db: Session) -> AnalysisSettings:
    value = repo.get(db, KEY)
    return AnalysisSettings.model_validate(value) if value is not None else AnalysisSettings()


def save(db: Session, value: AnalysisSettings) -> AnalysisSettings:
    repo.upsert(db, KEY, value.model_dump(mode="json"))
    db.commit()
    return value
