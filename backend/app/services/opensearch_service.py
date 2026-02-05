"""
OpenSearch Service

OpenSearch client with knn_vector indices for speakers, events, and audio embeddings.
"""

import datetime
import logging
from typing import Any

from opensearchpy import OpenSearch, RequestsHttpConnection

from app.core.config import settings
from app.core.constants import (
    CLAP_EMBEDDING_DIMENSION,
    EMBEDDING_DIMENSION_V4,
    OPENSEARCH_KNN_SETTINGS,
)

logger = logging.getLogger(__name__)

# Initialize OpenSearch client
opensearch_client: OpenSearch | None = None

try:
    opensearch_client = OpenSearch(
        hosts=[{"host": settings.OPENSEARCH_HOST, "port": int(settings.OPENSEARCH_PORT)}],
        http_auth=(settings.OPENSEARCH_USER, settings.OPENSEARCH_PASSWORD),
        use_ssl=False,
        verify_certs=settings.OPENSEARCH_VERIFY_CERTS,
        connection_class=RequestsHttpConnection,
    )
    logger.info("OpenSearch client initialized successfully")
except Exception as e:
    logger.error(f"Error initializing OpenSearch client: {e}")
    opensearch_client = None


def get_opensearch_client() -> OpenSearch | None:
    """
    Get the OpenSearch client, attempting lazy initialization if None.

    Returns:
        OpenSearch client instance, or None if connection fails.
    """
    global opensearch_client
    if opensearch_client is not None:
        return opensearch_client

    try:
        opensearch_client = OpenSearch(
            hosts=[{"host": settings.OPENSEARCH_HOST, "port": int(settings.OPENSEARCH_PORT)}],
            http_auth=(settings.OPENSEARCH_USER, settings.OPENSEARCH_PASSWORD),
            use_ssl=False,
            verify_certs=settings.OPENSEARCH_VERIFY_CERTS,
            connection_class=RequestsHttpConnection,
        )
        logger.info("OpenSearch client lazily initialized successfully")
        return opensearch_client
    except Exception as e:
        logger.warning(f"Lazy OpenSearch client initialization failed: {e}")
        return None


def ensure_indices_exist():
    """
    Ensure all required OpenSearch indices exist.
    """
    client = get_opensearch_client()
    if not client:
        logger.warning("OpenSearch client not initialized, skipping index creation")
        return

    try:
        # Create speaker index
        if not client.indices.exists(index=settings.OPENSEARCH_SPEAKER_INDEX):
            speaker_index_config = {
                "settings": {
                    "index": {
                        "number_of_shards": 1,
                        "number_of_replicas": 0,
                        "knn": True,
                    }
                },
                "mappings": {
                    "properties": {
                        "speaker_id": {"type": "keyword"},
                        "file_id": {"type": "keyword"},
                        "collection_id": {"type": "keyword"},
                        "name": {"type": "text"},
                        "verified": {"type": "boolean"},
                        "segment_count": {"type": "integer"},
                        "total_duration": {"type": "float"},
                        "created_at": {"type": "date"},
                        "updated_at": {"type": "date"},
                        "embedding": {
                            "type": "knn_vector",
                            "dimension": EMBEDDING_DIMENSION_V4,
                            **OPENSEARCH_KNN_SETTINGS,
                        },
                    }
                },
            }
            client.indices.create(
                index=settings.OPENSEARCH_SPEAKER_INDEX,
                body=speaker_index_config,
            )
            logger.info(f"Created speaker index: {settings.OPENSEARCH_SPEAKER_INDEX}")

        # Create event index
        if not client.indices.exists(index=settings.OPENSEARCH_EVENT_INDEX):
            event_index_config = {
                "settings": {
                    "index": {
                        "number_of_shards": 1,
                        "number_of_replicas": 0,
                        "knn": True,
                    }
                },
                "mappings": {
                    "properties": {
                        "event_id": {"type": "keyword"},
                        "file_id": {"type": "keyword"},
                        "label": {"type": "keyword"},
                        "category": {"type": "keyword"},
                        "start_time": {"type": "float"},
                        "end_time": {"type": "float"},
                        "confidence": {"type": "float"},
                        "created_at": {"type": "date"},
                        "embedding": {
                            "type": "knn_vector",
                            "dimension": CLAP_EMBEDDING_DIMENSION,
                            **OPENSEARCH_KNN_SETTINGS,
                        },
                    }
                },
            }
            client.indices.create(
                index=settings.OPENSEARCH_EVENT_INDEX,
                body=event_index_config,
            )
            logger.info(f"Created event index: {settings.OPENSEARCH_EVENT_INDEX}")

        # Create audio embedding index
        if not client.indices.exists(index=settings.OPENSEARCH_AUDIO_INDEX):
            audio_index_config = {
                "settings": {
                    "index": {
                        "number_of_shards": 1,
                        "number_of_replicas": 0,
                        "knn": True,
                    }
                },
                "mappings": {
                    "properties": {
                        "file_id": {"type": "keyword"},
                        "collection_id": {"type": "keyword"},
                        "chunk_index": {"type": "integer"},
                        "start_time": {"type": "float"},
                        "end_time": {"type": "float"},
                        "created_at": {"type": "date"},
                        "embedding": {
                            "type": "knn_vector",
                            "dimension": CLAP_EMBEDDING_DIMENSION,
                            **OPENSEARCH_KNN_SETTINGS,
                        },
                    }
                },
            }
            client.indices.create(
                index=settings.OPENSEARCH_AUDIO_INDEX,
                body=audio_index_config,
            )
            logger.info(f"Created audio index: {settings.OPENSEARCH_AUDIO_INDEX}")

    except Exception as e:
        logger.error(f"Error creating indices: {e}")


def add_speaker_embedding(
    speaker_id: str,
    file_id: str,
    name: str,
    embedding: list[float],
    collection_id: str | None = None,
    verified: bool = False,
    segment_count: int = 0,
    total_duration: float = 0.0,
) -> dict | None:
    """
    Add a speaker embedding to OpenSearch.

    Args:
        speaker_id: Speaker UUID
        file_id: Source file UUID
        name: Speaker name
        embedding: Voice embedding vector (256-dim)
        collection_id: Optional collection UUID
        verified: Whether speaker is verified
        segment_count: Number of segments
        total_duration: Total speaking duration

    Returns:
        OpenSearch response or None on error
    """
    client = get_opensearch_client()
    if not client:
        logger.warning("OpenSearch client not initialized")
        return None

    try:
        doc = {
            "speaker_id": speaker_id,
            "file_id": file_id,
            "collection_id": collection_id,
            "name": name,
            "verified": verified,
            "segment_count": segment_count,
            "total_duration": total_duration,
            "created_at": datetime.datetime.now().isoformat(),
            "updated_at": datetime.datetime.now().isoformat(),
            "embedding": embedding,
        }

        response = client.index(
            index=settings.OPENSEARCH_SPEAKER_INDEX,
            body=doc,
            id=speaker_id,
        )
        logger.info(f"Indexed speaker embedding for {speaker_id}")
        return response

    except Exception as e:
        logger.error(f"Error adding speaker embedding: {e}")
        return None


def get_speaker_embedding(speaker_id: str) -> list[float] | None:
    """
    Get a speaker's embedding from OpenSearch.

    Args:
        speaker_id: Speaker UUID

    Returns:
        Embedding vector or None if not found
    """
    client = get_opensearch_client()
    if not client:
        return None

    try:
        response = client.get(
            index=settings.OPENSEARCH_SPEAKER_INDEX,
            id=speaker_id,
        )
        if response and "_source" in response:
            return response["_source"].get("embedding")
        return None

    except Exception as e:
        logger.warning(f"Error getting speaker embedding: {e}")
        return None


def find_matching_speaker(
    embedding: list[float],
    user_id: int = 1,
    threshold: float = 0.7,
    collection_ids: list[str] | None = None,
    exclude_speaker_ids: list[str] | None = None,
) -> dict[str, Any] | None:
    """
    Find a matching speaker for a given embedding.

    Args:
        embedding: Query embedding vector
        user_id: User ID (unused, for API compatibility)
        threshold: Minimum similarity threshold
        collection_ids: Optional collection filter
        exclude_speaker_ids: Speaker IDs to exclude

    Returns:
        Match info dict or None
    """
    client = get_opensearch_client()
    if not client:
        return None

    try:
        # Build filters
        filters: list[dict] = []
        if collection_ids:
            filters.append({"terms": {"collection_id": collection_ids}})
        if exclude_speaker_ids:
            filters.append({"bool": {"must_not": {"terms": {"speaker_id": exclude_speaker_ids}}}})

        # KNN query
        query: dict[str, Any] = {
            "size": 5,
            "query": {
                "knn": {
                    "embedding": {
                        "vector": embedding,
                        "k": 5,
                    }
                }
            },
        }

        if filters:
            query["query"]["knn"]["embedding"]["filter"] = {"bool": {"filter": filters}}

        response = client.search(
            index=settings.OPENSEARCH_SPEAKER_INDEX,
            body=query,
        )

        if response["hits"]["hits"]:
            hit = response["hits"]["hits"][0]
            score = hit["_score"]
            if score >= threshold:
                source = hit["_source"]
                return {
                    "speaker_uuid": source["speaker_id"],
                    "name": source["name"],
                    "confidence": score,
                    "media_file_id": source.get("file_id"),
                    "collection_ids": [source.get("collection_id")]
                    if source.get("collection_id")
                    else [],
                }

        return None

    except Exception as e:
        logger.error(f"Error finding matching speaker: {e}")
        return None


def update_speaker_display_name(speaker_id: str, display_name: str) -> dict | None:
    """
    Update a speaker's display name.

    Args:
        speaker_id: Speaker UUID
        display_name: New display name

    Returns:
        OpenSearch response or None
    """
    client = get_opensearch_client()
    if not client:
        return None

    try:
        response = client.update(
            index=settings.OPENSEARCH_SPEAKER_INDEX,
            id=speaker_id,
            body={
                "doc": {
                    "name": display_name,
                    "updated_at": datetime.datetime.now().isoformat(),
                }
            },
        )
        logger.info(f"Updated speaker name for {speaker_id}")
        return response

    except Exception as e:
        logger.error(f"Error updating speaker name: {e}")
        return None


def merge_speaker_embeddings(
    source_id: str,
    target_id: str,
    collection_ids: list[str],
) -> dict | None:
    """
    Merge two speaker embeddings.

    Args:
        source_id: Source speaker to delete
        target_id: Target speaker to keep
        collection_ids: Updated collection IDs

    Returns:
        OpenSearch response or None
    """
    client = get_opensearch_client()
    if not client:
        return None

    try:
        # Delete source
        client.delete(index=settings.OPENSEARCH_SPEAKER_INDEX, id=source_id)

        # Update target
        response = client.update(
            index=settings.OPENSEARCH_SPEAKER_INDEX,
            id=target_id,
            body={
                "doc": {
                    "collection_ids": collection_ids,
                    "updated_at": datetime.datetime.now().isoformat(),
                }
            },
        )
        logger.info(f"Merged speaker {source_id} into {target_id}")
        return response

    except Exception as e:
        logger.error(f"Error merging speakers: {e}")
        return None


def add_event_embedding(
    event_id: str,
    file_id: str,
    label: str,
    category: str,
    start_time: float,
    end_time: float,
    confidence: float,
    embedding: list[float],
) -> dict | None:
    """
    Add a sound event embedding to OpenSearch.

    Args:
        event_id: Event UUID
        file_id: Source file UUID
        label: Event label
        category: Event category
        start_time: Start time in seconds
        end_time: End time in seconds
        confidence: Detection confidence
        embedding: CLAP embedding vector

    Returns:
        OpenSearch response or None
    """
    client = get_opensearch_client()
    if not client:
        return None

    try:
        doc = {
            "event_id": event_id,
            "file_id": file_id,
            "label": label,
            "category": category,
            "start_time": start_time,
            "end_time": end_time,
            "confidence": confidence,
            "created_at": datetime.datetime.now().isoformat(),
            "embedding": embedding,
        }

        response = client.index(
            index=settings.OPENSEARCH_EVENT_INDEX,
            body=doc,
            id=event_id,
        )
        logger.info(f"Indexed event embedding for {event_id}")
        return response

    except Exception as e:
        logger.error(f"Error adding event embedding: {e}")
        return None


def search_similar_events(
    embedding: list[float],
    threshold: float = 0.5,
    limit: int = 10,
    file_id: str | None = None,
) -> list[dict[str, Any]]:
    """
    Search for similar sound events.

    Args:
        embedding: Query CLAP embedding
        threshold: Minimum similarity threshold
        limit: Maximum results
        file_id: Optional file filter

    Returns:
        List of matching events
    """
    client = get_opensearch_client()
    if not client:
        return []

    try:
        query: dict[str, Any] = {
            "size": limit,
            "query": {
                "knn": {
                    "embedding": {
                        "vector": embedding,
                        "k": limit,
                    }
                }
            },
        }

        if file_id:
            query["query"]["knn"]["embedding"]["filter"] = {"term": {"file_id": file_id}}

        response = client.search(
            index=settings.OPENSEARCH_EVENT_INDEX,
            body=query,
        )

        results = []
        for hit in response["hits"]["hits"]:
            if hit["_score"] >= threshold:
                source = hit["_source"]
                results.append(
                    {
                        "event_id": source["event_id"],
                        "file_id": source["file_id"],
                        "label": source["label"],
                        "category": source["category"],
                        "start_time": source["start_time"],
                        "end_time": source["end_time"],
                        "similarity": hit["_score"],
                    }
                )

        return results

    except Exception as e:
        logger.error(f"Error searching events: {e}")
        return []
