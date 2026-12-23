"""Search by description and by example over the embedded audio windows (understanding plan 3.5).

A text query is embedded by the `query` worker (`openaudio.embed_text`); the API polls its Celery
`AsyncResult` for at most SEARCH_TIMEOUT_S and answers 503 `query_unavailable` after that.
"Similar" averages the stored windows of a range, so it needs no model.
"""

from __future__ import annotations

import logging
from functools import partial
from typing import Any
from uuid import UUID

import anyio
import numpy as np
from sqlalchemy.orm import Session

from app.analysis.scoring import Hit, group_hits
from app.core.config import Settings
from app.core.errors import Conflict, NotFound, Unavailable
from app.repositories import collections as coll_repo
from app.repositories import search as repo
from app.schemas.understanding import (
    SearchHit,
    SearchRange,
    SearchRecording,
    SearchResults,
    SimilarRequest,
    ToolSearchHit,
    ToolSearchResults,
)
from app.services.polling import poll_until
from app.services.recordings import get_row

log = logging.getLogger(__name__)
WINDOWS_PER_RESULT = 10  # windows fetched per recording asked for, so ranges can merge
POLL_S = 0.05  # a warm query worker answers in well under a second


def _outcome(result: Any) -> tuple[bool, Any] | None:
    """(succeeded, value or error) once the task has finished."""
    return (result.successful(), result.result) if result.ready() else None


async def embed_query(settings: Settings, text: str) -> list[float]:
    """The query worker's text embedding, or Unavailable within the timeout. No thread waits for
    the worker (`polling.poll_until`)."""
    from kombu.exceptions import OperationalError

    from app.core.celery import EMBED_TEXT_TASK, QUERY_QUEUE, celery_app

    def send() -> Any:
        # A query not started by the time this search gives up is skipped by the worker, so the
        # one-at-a-time query queue never spends time on an answer nobody reads.
        result = celery_app.send_task(
            EMBED_TEXT_TASK, args=[text], queue=QUERY_QUEUE, expires=settings.search_timeout_s
        )
        # The Redis backend subscribes on send; this result is polled, so unsubscribe, or the
        # published vector would sit unread on the pub/sub connection.
        result.backend.remove_pending_result(result)
        return result

    try:
        result = await anyio.to_thread.run_sync(send)
    except (OperationalError, OSError) as exc:
        raise Unavailable("search cannot reach the queue", code="query_unavailable") from exc
    try:
        outcome = await poll_until(
            partial(_outcome, result), timeout_s=settings.search_timeout_s, interval_s=POLL_S
        )
    except Exception as exc:  # the result store failed; shown, never swallowed
        log.warning("embed_text failed: %s", exc)
        raise Unavailable(f"the search model failed: {exc}", code="query_unavailable") from exc
    finally:
        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(result.forget)
    if outcome is None:
        raise Unavailable(
            f"the search model did not answer in {settings.search_timeout_s:.0f} s; is the "
            "query worker running?",
            code="query_unavailable",
        )
    succeeded, value = outcome
    if not succeeded:  # the worker's own error, rebuilt by Celery
        log.warning("embed_text failed: %s", value)
        raise Unavailable(f"the search model failed: {value}", code="query_unavailable")
    return [float(x) for x in value]


def _results(db: Session, hits: list[Hit], limit: int) -> list[SearchHit]:
    groups = group_hits(hits, limit)
    recs = repo.recordings(db, [g.recording_id for g in groups])
    return [
        SearchHit(
            recording=SearchRecording(
                id=recs[g.recording_id].public_id,
                name=recs[g.recording_id].name,
                duration_s=recs[g.recording_id].duration_s,
            ),
            score=round(g.score, 4),
            ranges=[SearchRange(start_s=a, end_s=b, score=s) for a, b, s in g.ranges],
        )
        for g in groups
        if g.recording_id in recs
    ]


def search(
    db: Session, vector: list[float], *, collection: UUID | None, limit: int
) -> SearchResults:
    collection_id = None
    if collection is not None:
        coll = coll_repo.by_public_id(db, collection)
        if coll is None:
            raise NotFound("collection not found")
        collection_id = coll.id
    rows = repo.nearest(db, vector, k=limit * WINDOWS_PER_RESULT, collection_id=collection_id)
    return SearchResults(items=_results(db, [Hit(*r) for r in rows], limit))


def similar(db: Session, body: SimilarRequest) -> SearchResults:
    """Audio like a range of a recording: the mean of its stored windows, other audio only."""
    rec = get_row(db, body.recording_id)
    vectors = repo.in_range(db, rec.id, body.start_s, body.end_s)
    if not vectors:
        raise Conflict(
            "this range has no search windows yet; run the embed step on the recording",
            code="not_indexed",
        )
    mean = np.mean(np.asarray(vectors, dtype=np.float32), axis=0)
    norm = float(np.linalg.norm(mean))
    query = (mean / norm if norm > 0 else mean).tolist()
    rows = repo.nearest(
        db,
        query,
        k=body.limit * WINDOWS_PER_RESULT,
        exclude=(rec.id, body.start_s, body.end_s),
    )
    return SearchResults(items=_results(db, [Hit(*r) for r in rows], body.limit))


def for_tool(results: SearchResults, settings: Settings) -> ToolSearchResults:
    base = settings.public_base_url.rstrip("/")
    return ToolSearchResults(
        items=[
            ToolSearchHit(
                **hit.model_dump(),
                url=f"{base}/r/{hit.recording.id}"
                + (f"?t={hit.ranges[0].start_s:g}" if hit.ranges else ""),
            )
            for hit in results.items
        ]
    )
