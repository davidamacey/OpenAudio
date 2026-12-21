"""Analysis defaults stored in `settings` under one key; upload and `/analyze` read them (BE L5)."""

from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import Setting
from app.schemas.system import AnalysisSettings

KEY = "analysis"


def load(db: Session) -> AnalysisSettings:
    row = db.get(Setting, KEY)
    return AnalysisSettings.model_validate(row.value) if row is not None else AnalysisSettings()


def save(db: Session, value: AnalysisSettings) -> AnalysisSettings:
    data = value.model_dump(mode="json")
    db.execute(
        insert(Setting)
        .values(key=KEY, value=data)
        .on_conflict_do_update(
            index_elements=[Setting.key], set_={"value": data, "updated_at": func.now()}
        )
    )
    db.commit()
    return value
