"""
Collection Service

Business logic for collection management.
"""

from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.utils import escape_like
from app.db.models.audio_file import AudioFile
from app.db.models.collection import Collection


class CollectionService:
    """
    Service class for collection operations.
    """

    def __init__(self, db: Session):
        self.db = db

    def create_collection(
        self,
        name: str,
        description: str | None = None,
        metadata: dict | None = None,
    ) -> Collection:
        """
        Create a new collection.

        Args:
            name: Collection name
            description: Optional description
            metadata: Optional metadata dictionary

        Returns:
            Created collection
        """
        collection = Collection(
            name=name,
            description=description,
            collection_metadata=metadata or {},
        )
        self.db.add(collection)
        self.db.commit()
        self.db.refresh(collection)
        return collection

    def get_collection(self, collection_id: UUID, eager: bool = True) -> Collection | None:
        """
        Get a collection by ID.

        Args:
            collection_id: Collection UUID
            eager: If True, eagerly load files and speakers

        Returns:
            Collection or None if not found
        """
        query = self.db.query(Collection).filter(Collection.id == collection_id)
        if eager:
            query = query.options(
                selectinload(Collection.files),
                selectinload(Collection.speakers),
            )
        return query.first()

    def list_collections(
        self,
        skip: int = 0,
        limit: int = 100,
        search: str | None = None,
    ) -> list[dict]:
        """
        List collections with optional filtering.
        Returns lightweight dicts with file_count from SQL (no eager loading).

        Args:
            skip: Number of items to skip
            limit: Maximum items to return
            search: Optional search term for name/description

        Returns:
            List of collection dicts with file_count and total_duration
        """
        # Use a subquery for file counts to avoid loading all relationships
        file_count_sq = (
            self.db.query(
                AudioFile.collection_id,
                func.count(AudioFile.id).label("file_count"),
                func.coalesce(func.sum(AudioFile.duration), 0).label("total_duration"),
            )
            .group_by(AudioFile.collection_id)
            .subquery()
        )

        query = self.db.query(
            Collection,
            func.coalesce(file_count_sq.c.file_count, 0).label("file_count"),
            func.coalesce(file_count_sq.c.total_duration, 0).label("total_duration"),
        ).outerjoin(file_count_sq, Collection.id == file_count_sq.c.collection_id)

        if search:
            search_term = f"%{escape_like(search)}%"
            query = query.filter(
                (Collection.name.ilike(search_term)) | (Collection.description.ilike(search_term))
            )

        query = query.order_by(Collection.created_at.desc())
        rows = query.offset(skip).limit(limit).all()

        results = []
        for collection, fc, td in rows:
            results.append(
                {
                    "id": collection.id,
                    "name": collection.name,
                    "description": collection.description,
                    "metadata": collection.collection_metadata,
                    "created_at": collection.created_at,
                    "updated_at": collection.updated_at,
                    "file_count": fc,
                    "total_duration": float(td),
                }
            )
        return results

    def update_collection(
        self,
        collection_id: UUID,
        name: str | None = None,
        description: str | None = None,
        metadata: dict | None = None,
    ) -> Collection | None:
        """
        Update a collection.

        Args:
            collection_id: Collection UUID
            name: New name (optional)
            description: New description (optional)
            metadata: New metadata (optional)

        Returns:
            Updated collection or None if not found
        """
        collection = self.get_collection(collection_id)
        if not collection:
            return None

        if name is not None:
            collection.name = name
        if description is not None:
            collection.description = description
        if metadata is not None:
            collection.collection_metadata = metadata

        self.db.commit()
        self.db.refresh(collection)
        return collection

    def delete_collection(
        self,
        collection_id: UUID,
        delete_files: bool = False,
    ) -> bool:
        """
        Delete a collection.

        Args:
            collection_id: Collection UUID
            delete_files: If True, also delete associated files

        Returns:
            True if deleted, False if not found
        """
        collection = self.get_collection(collection_id)
        if not collection:
            return False

        if delete_files:
            # Files will be cascade deleted
            pass
        else:
            # Remove file associations without deleting files
            for file in collection.files:
                file.collection_id = None
            self.db.flush()

        self.db.delete(collection)
        self.db.commit()
        return True

    def add_file_to_collection(
        self,
        collection_id: UUID,
        file_id: UUID,
    ) -> Collection | None:
        """
        Add a file to a collection.

        Args:
            collection_id: Collection UUID
            file_id: File UUID

        Returns:
            Updated collection or None if not found
        """
        collection = self.get_collection(collection_id)
        if not collection:
            return None

        file = self.db.query(AudioFile).filter(AudioFile.id == file_id).first()
        if not file:
            return None

        file.collection_id = collection_id
        self.db.commit()
        self.db.refresh(collection)
        return collection

    def remove_file_from_collection(
        self,
        collection_id: UUID,
        file_id: UUID,
    ) -> Collection | None:
        """
        Remove a file from a collection.

        Args:
            collection_id: Collection UUID
            file_id: File UUID

        Returns:
            Updated collection or None if not found
        """
        collection = self.get_collection(collection_id)
        if not collection:
            return None

        file = (
            self.db.query(AudioFile)
            .filter(
                AudioFile.id == file_id,
                AudioFile.collection_id == collection_id,
            )
            .first()
        )

        if not file:
            return None

        file.collection_id = None
        self.db.commit()
        self.db.refresh(collection)
        return collection

    def get_collection_stats(self, collection_id: UUID) -> dict | None:
        """
        Get statistics for a collection.

        Args:
            collection_id: Collection UUID

        Returns:
            Statistics dictionary or None if not found
        """
        collection = self.get_collection(collection_id)
        if not collection:
            return None

        return {
            "id": str(collection.id),
            "name": collection.name,
            "file_count": collection.file_count,
            "total_duration": collection.total_duration,
            "speaker_count": len(collection.speakers) if collection.speakers else 0,
            "created_at": collection.created_at.isoformat() if collection.created_at else None,
        }
