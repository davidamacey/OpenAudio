"""
Speaker Clustering Service

Cross-file speaker clustering using AgglomerativeClustering.
"""

import logging

import numpy as np
from sklearn.cluster import AgglomerativeClustering
from sklearn.metrics.pairwise import cosine_similarity

from app.core.constants import (
    EMBEDDING_DIMENSION_V4,
    SPEAKER_CLUSTERING_THRESHOLD_NORMAL,
)

logger = logging.getLogger(__name__)


class SpeakerClusteringService:
    """
    Service for clustering speakers across multiple files.

    Uses agglomerative clustering with cosine similarity to group
    speakers with similar voice characteristics.
    """

    def __init__(
        self,
        threshold: float = SPEAKER_CLUSTERING_THRESHOLD_NORMAL,
        min_samples: int = 1,
    ):
        """
        Initialize clustering service.

        Args:
            threshold: Distance threshold for clustering (0-1, higher = more strict)
            min_samples: Minimum samples per cluster
        """
        self.threshold = threshold
        self.min_samples = min_samples

    def cluster_embeddings(
        self,
        embeddings: np.ndarray,
        speaker_ids: list[str],
    ) -> dict[int, list[str]]:
        """
        Cluster speaker embeddings.

        Args:
            embeddings: Array of shape (n_speakers, embedding_dim)
            speaker_ids: List of speaker IDs corresponding to embeddings

        Returns:
            Dictionary mapping cluster ID to list of speaker IDs
        """
        if len(embeddings) == 0:
            return {}

        if len(embeddings) == 1:
            return {0: [speaker_ids[0]]}

        # Normalize embeddings
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        normalized = embeddings / (norms + 1e-10)

        # Compute distance matrix (1 - cosine similarity)
        similarity = cosine_similarity(normalized)
        distance = 1 - similarity

        # Perform agglomerative clustering
        clustering = AgglomerativeClustering(
            n_clusters=None,
            distance_threshold=1 - self.threshold,  # Convert similarity to distance
            metric="precomputed",
            linkage="average",
        )

        labels = clustering.fit_predict(distance)

        # Group speakers by cluster
        clusters: dict[int, list[str]] = {}
        for speaker_id, label in zip(speaker_ids, labels, strict=False):
            if label not in clusters:
                clusters[label] = []
            clusters[label].append(speaker_id)

        logger.info(
            f"Clustered {len(speaker_ids)} speakers into {len(clusters)} clusters "
            f"(threshold={self.threshold})"
        )

        return clusters

    def find_matches(
        self,
        query_embedding: np.ndarray,
        embeddings: np.ndarray,
        speaker_ids: list[str],
        threshold: float | None = None,
        top_k: int = 5,
    ) -> list[tuple[str, float]]:
        """
        Find speakers matching a query embedding.

        Args:
            query_embedding: Query embedding vector
            embeddings: Array of candidate embeddings
            speaker_ids: List of speaker IDs
            threshold: Minimum similarity threshold (default: self.threshold)
            top_k: Maximum matches to return

        Returns:
            List of (speaker_id, similarity) tuples, sorted by similarity
        """
        if len(embeddings) == 0:
            return []

        threshold = threshold or self.threshold

        # Normalize
        query_norm = query_embedding / (np.linalg.norm(query_embedding) + 1e-10)
        embed_norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        normalized = embeddings / (embed_norms + 1e-10)

        # Compute similarities
        similarities = np.dot(normalized, query_norm)

        # Filter by threshold and get top-k
        matches = []
        for speaker_id, sim in zip(speaker_ids, similarities, strict=False):
            if sim >= threshold:
                matches.append((speaker_id, float(sim)))

        # Sort by similarity (descending)
        matches.sort(key=lambda x: x[1], reverse=True)

        return matches[:top_k]

    def compute_centroid(
        self,
        embeddings: np.ndarray,
        weights: np.ndarray | None = None,
    ) -> np.ndarray:
        """
        Compute the centroid of a set of embeddings.

        Args:
            embeddings: Array of embeddings
            weights: Optional weights for each embedding

        Returns:
            Centroid embedding vector
        """
        if len(embeddings) == 0:
            return np.zeros(EMBEDDING_DIMENSION_V4)

        if weights is None:
            centroid = np.mean(embeddings, axis=0)
        else:
            weights = weights / np.sum(weights)
            centroid = np.average(embeddings, axis=0, weights=weights)

        # Normalize
        centroid = centroid / (np.linalg.norm(centroid) + 1e-10)

        return centroid

    def merge_clusters(
        self,
        clusters: dict[int, list[str]],
        embeddings_map: dict[str, np.ndarray],
        threshold: float | None = None,
    ) -> dict[int, list[str]]:
        """
        Merge similar clusters.

        Args:
            clusters: Current cluster assignments
            embeddings_map: Mapping of speaker ID to embedding
            threshold: Merge threshold (default: self.threshold)

        Returns:
            Updated cluster assignments
        """
        threshold = threshold or self.threshold

        # Compute cluster centroids
        centroids = {}
        for cluster_id, speaker_ids in clusters.items():
            embeddings = np.array([embeddings_map[sid] for sid in speaker_ids])
            centroids[cluster_id] = self.compute_centroid(embeddings)

        # Find similar clusters
        cluster_ids = list(centroids.keys())
        centroid_array = np.array([centroids[cid] for cid in cluster_ids])

        similarity = cosine_similarity(centroid_array)

        # Merge similar clusters
        merged = {}
        merged_into: dict[int, int] = {}

        for i, cid_i in enumerate(cluster_ids):
            if cid_i in merged_into:
                continue

            merged[cid_i] = list(clusters[cid_i])

            for j, cid_j in enumerate(cluster_ids[i + 1 :], start=i + 1):
                if cid_j in merged_into:
                    continue

                if similarity[i, j] >= threshold:
                    merged[cid_i].extend(clusters[cid_j])
                    merged_into[cid_j] = cid_i
                    logger.info(
                        f"Merged cluster {cid_j} into {cid_i} "
                        f"(similarity={similarity[i, j]:.3f})"
                    )

        # Renumber clusters
        final_clusters = {}
        for new_id, (_old_id, speakers) in enumerate(merged.items()):
            final_clusters[new_id] = speakers

        return final_clusters


def cluster_collection_speakers(
    collection_id: str,
    threshold: float = SPEAKER_CLUSTERING_THRESHOLD_NORMAL,
    db_session=None,
) -> dict:
    """
    Cluster all speakers in a collection.

    Args:
        collection_id: Collection UUID
        threshold: Clustering threshold
        db_session: Database session

    Returns:
        Clustering results dictionary
    """

    if db_session is None:
        from app.db.session import SessionManager

        with SessionManager() as db:
            return _do_cluster_collection(collection_id, threshold, db)
    else:
        return _do_cluster_collection(collection_id, threshold, db_session)


def _do_cluster_collection(
    collection_id: str,
    threshold: float,
    db,
) -> dict:
    """Internal function to perform clustering."""
    from app.db.models.speaker import Speaker
    from app.services.opensearch_service import get_speaker_embedding

    # Get all speakers in collection
    speakers = db.query(Speaker).filter(Speaker.collection_id == collection_id).all()

    if not speakers:
        return {"clusters": {}, "speaker_count": 0}

    # Collect embeddings
    embeddings = []
    speaker_ids = []

    for speaker in speakers:
        embedding = get_speaker_embedding(str(speaker.id))
        if embedding is not None:
            embeddings.append(embedding)
            speaker_ids.append(str(speaker.id))

    if not embeddings:
        return {"clusters": {}, "speaker_count": len(speakers), "with_embeddings": 0}

    # Perform clustering
    service = SpeakerClusteringService(threshold=threshold)
    clusters = service.cluster_embeddings(
        np.array(embeddings),
        speaker_ids,
    )

    return {
        "clusters": clusters,
        "speaker_count": len(speakers),
        "with_embeddings": len(embeddings),
        "cluster_count": len(clusters),
        "threshold": threshold,
    }
