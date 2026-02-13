"""
Speaker Search Service

pgvector-based cosine similarity search for speaker embeddings.
Replaces the former OpenSearch KNN search.
"""

import logging
from typing import Any

from sqlalchemy.orm import Session

from app.db.models.speaker import Speaker

logger = logging.getLogger(__name__)


def find_matching_speaker(
    db: Session,
    embedding: list[float],
    threshold: float = 0.7,
    collection_ids: list[str] | None = None,
    exclude_speaker_ids: list[str] | None = None,
    limit: int = 5,
) -> dict[str, Any] | None:
    """
    Find the best matching speaker for a given embedding using pgvector cosine similarity.

    Args:
        db: SQLAlchemy session
        embedding: Query embedding vector (256-dim)
        threshold: Minimum similarity threshold (0-1)
        collection_ids: Optional collection filter
        exclude_speaker_ids: Speaker IDs to exclude from results
        limit: Maximum candidates to consider

    Returns:
        Match info dict with keys: speaker_uuid, name, confidence, media_file_id, collection_ids
        or None if no match above threshold
    """
    # cosine_distance returns 1 - cosine_similarity, so similarity = 1 - distance
    distance_col = Speaker.embedding.cosine_distance(embedding)
    similarity_col = (1 - distance_col).label("similarity")

    query = db.query(
        Speaker.id,
        Speaker.name,
        Speaker.file_id,
        Speaker.collection_id,
        similarity_col,
    ).filter(Speaker.embedding.isnot(None))

    if collection_ids:
        query = query.filter(Speaker.collection_id.in_(collection_ids))

    if exclude_speaker_ids:
        query = query.filter(Speaker.id.notin_(exclude_speaker_ids))

    query = query.order_by(distance_col).limit(limit)

    results = query.all()

    for row in results:
        if row.similarity >= threshold:
            return {
                "speaker_uuid": str(row.id),
                "name": row.name,
                "confidence": float(row.similarity),
                "media_file_id": str(row.file_id) if row.file_id else None,
                "collection_ids": [str(row.collection_id)] if row.collection_id else [],
            }

    return None
