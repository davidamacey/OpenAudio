"""
Collection Service

Business logic for collection management.
"""

from uuid import UUID

from sqlalchemy.orm import Session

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
            metadata=metadata or {},
        )
        self.db.add(collection)
        self.db.commit()
        self.db.refresh(collection)
        return collection

    def get_collection(self, collection_id: UUID) -> Collection | None:
        """
        Get a collection by ID.

        Args:
            collection_id: Collection UUID

        Returns:
            Collection or None if not found
        """
        return self.db.query(Collection).filter(Collection.id == collection_id).first()

    def list_collections(
        self,
        skip: int = 0,
        limit: int = 100,
        search: str | None = None,
    ) -> list[Collection]:
        """
        List collections with optional filtering.

        Args:
            skip: Number of items to skip
            limit: Maximum items to return
            search: Optional search term for name/description

        Returns:
            List of collections
        """
        query = self.db.query(Collection)

        if search:
            search_term = f"%{search}%"
            query = query.filter(
                (Collection.name.ilike(search_term)) | (Collection.description.ilike(search_term))
            )

        query = query.order_by(Collection.created_at.desc())
        return query.offset(skip).limit(limit).all()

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
            collection.metadata = metadata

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
