"""A bulk delete of recordings, as a plain Celery task: it has no job row, and the API polls its
result. It runs on the worker engine (longer statement and lock bounds than a request) and deletes
one family per transaction, so a long list neither times out nor fails as a whole."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.core.celery import DELETE_TASK, celery_app
from app.db.session import session_scope
from app.services import recordings
from app.storage.local import get_storage


@celery_app.task(name=DELETE_TASK, ignore_result=False)
def delete_recordings(recording_ids: list[str]) -> dict[str, Any]:
    with session_scope() as db:
        done = recordings.delete_recordings(db, get_storage(), [UUID(i) for i in recording_ids])
    return {
        "kind": recordings.DELETE_RESULT_KIND,
        "deleted": done.deleted,
        "busy": done.busy,
        "failed": done.failed,
        "files_left": done.files_left,
    }
