"""
Tests for service layer.

Covers: collection_service CRUD operations with correct attribute mapping.
"""

import pytest
from sqlalchemy.orm import Session

from app.db.models import AudioFile, Collection, Speaker
from app.services.collection_service import CollectionService


class TestCollectionService:
    def test_create_collection(self, db):
        svc = CollectionService(db)
        c = svc.create_collection(
            name="Test Collection",
            description="A test",
            metadata={"env": "test"},
        )
        assert c.name == "Test Collection"
        assert c.description == "A test"
        assert c.collection_metadata == {"env": "test"}

    def test_create_collection_without_metadata(self, db):
        svc = CollectionService(db)
        c = svc.create_collection(name="Minimal")
        assert c.name == "Minimal"
        assert c.collection_metadata == {}

    def test_get_collection(self, db, create_collection):
        c = create_collection(name="FindMe")
        db.flush()

        svc = CollectionService(db)
        found = svc.get_collection(c.id)
        assert found is not None
        assert found.name == "FindMe"

    def test_get_collection_not_found(self, db):
        import uuid

        svc = CollectionService(db)
        found = svc.get_collection(uuid.uuid4())
        assert found is None

    def test_list_collections(self, db, create_collection):
        create_collection(name="A")
        create_collection(name="B")
        db.flush()

        svc = CollectionService(db)
        collections = svc.list_collections()
        names = [c.name for c in collections]
        assert "A" in names
        assert "B" in names

    def test_update_collection(self, db, create_collection):
        c = create_collection(name="Before")
        db.flush()

        svc = CollectionService(db)
        updated = svc.update_collection(
            c.id,
            name="After",
            metadata={"updated": True},
        )
        assert updated.name == "After"
        assert updated.collection_metadata == {"updated": True}

    def test_delete_collection(self, db, create_collection):
        c = create_collection()
        db.flush()
        cid = c.id

        svc = CollectionService(db)
        svc.delete_collection(cid)
        db.flush()

        assert db.get(Collection, cid) is None

    def test_add_file_to_collection(self, db, create_collection, create_audio_file):
        c = create_collection()
        af = create_audio_file()
        db.flush()

        svc = CollectionService(db)
        svc.add_file_to_collection(c.id, af.id)
        db.flush()
        db.expire_all()

        assert af.collection_id == c.id

    def test_remove_file_from_collection(self, db, create_collection, create_audio_file):
        c = create_collection()
        af = create_audio_file(collection_id=c.id)
        db.flush()

        svc = CollectionService(db)
        svc.remove_file_from_collection(c.id, af.id)
        db.flush()
        db.expire_all()

        assert af.collection_id is None
        # File should still exist
        assert db.get(AudioFile, af.id) is not None

    def test_delete_collection_preserves_files(self, db, create_collection, create_audio_file):
        c = create_collection()
        af = create_audio_file(collection_id=c.id)
        db.flush()
        af_id = af.id

        svc = CollectionService(db)
        svc.delete_collection(c.id, delete_files=False)
        db.flush()
        db.expire_all()

        surviving = db.get(AudioFile, af_id)
        assert surviving is not None
        assert surviving.collection_id is None


class TestCollectionMetadataIntegrity:
    """Verify the metadata field mapping works end-to-end."""

    def test_metadata_stored_as_collection_metadata(self, db):
        """Service writes to collection_metadata, not metadata."""
        svc = CollectionService(db)
        c = svc.create_collection(name="Test", metadata={"key": "value"})
        db.flush()

        # Verify at the ORM level
        assert c.collection_metadata == {"key": "value"}

        # Verify at the SQL level
        from sqlalchemy import text

        row = db.execute(
            text("SELECT collection_metadata FROM collections WHERE id = :id"),
            {"id": c.id},
        ).first()
        import json

        stored = row[0] if isinstance(row[0], dict) else json.loads(row[0])
        assert stored == {"key": "value"}

    def test_metadata_roundtrip_through_schema(self, db):
        """Create via service, serialize via Pydantic, verify JSON uses 'metadata'."""
        from app.schemas.collection import CollectionResponse

        svc = CollectionService(db)
        c = svc.create_collection(name="Test", metadata={"round": "trip"})
        db.flush()
        db.expire(c)

        response = CollectionResponse.model_validate(c)
        json_data = response.model_dump()

        assert "metadata" in json_data
        assert "collection_metadata" not in json_data
        assert json_data["metadata"] == {"round": "trip"}
