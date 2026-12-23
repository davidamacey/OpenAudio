"""The integrity check of a stored original, as a plain Celery task: it has no job row, and the API
polls its result."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.core.celery import VERIFY_TASK, celery_app
from app.db.session import session_scope
from app.services import recordings
from app.storage.local import get_storage


@celery_app.task(name=VERIFY_TASK, ignore_result=False)
def verify_original(recording_id: str) -> dict[str, Any]:
    with session_scope() as db:
        report = recordings.verify_original(db, get_storage(), UUID(recording_id))
    return report.model_dump(mode="json")
