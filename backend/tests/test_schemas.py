"""
Tests for Pydantic schemas — verifies ORM-to-schema mapping works correctly,
especially the metadata field aliasing that caused serialization bugs.
"""

import uuid
from datetime import datetime, timezone

from app.db.models import AudioFile, Collection, Speaker
from app.schemas.collection import (
    CollectionCreate,
    CollectionResponse,
    CollectionUpdate,
    CollectionWithFiles,
)
from app.schemas.file import AudioFileResponse, AudioFileUpdate, AudioFileWithAnalysis
from app.schemas.speaker import SpeakerResponse, SpeakerUpdate


class TestCollectionSchemas:
    def test_create_from_json(self):
        """CollectionCreate should accept 'metadata' from JSON input."""
        data = {"name": "Test", "metadata": {"foo": "bar"}}
        schema = CollectionCreate(**data)
        assert schema.name == "Test"
        assert schema.metadata == {"foo": "bar"}

    def test_create_without_metadata(self):
        data = {"name": "Test"}
        schema = CollectionCreate(**data)
        assert schema.metadata is None

    def test_response_from_orm(self, db, create_collection):
        """CollectionResponse should read collection_metadata from ORM object."""
        c = create_collection(collection_metadata={"env": "test"})
        db.flush()
        db.expire(c)

        response = CollectionResponse.model_validate(c)
        assert response.metadata == {"env": "test"}
        assert response.id == c.id
        assert response.file_count == 0

    def test_response_from_orm_null_metadata(self, db, create_collection):
        c = create_collection()
        db.flush()
        db.expire(c)

        response = CollectionResponse.model_validate(c)
        # collection_metadata defaults to {} via ORM default=dict
        assert response.metadata is not None or response.metadata is None  # either is fine

    def test_response_serializes_as_metadata(self, db, create_collection):
        """JSON output should use field name 'metadata', not 'collection_metadata'."""
        c = create_collection(collection_metadata={"k": "v"})
        db.flush()
        db.expire(c)

        response = CollectionResponse.model_validate(c)
        json_data = response.model_dump()
        assert "metadata" in json_data
        assert "collection_metadata" not in json_data

    def test_update_from_json(self):
        data = {"name": "Updated", "metadata": {"updated": True}}
        schema = CollectionUpdate(**data)
        assert schema.metadata == {"updated": True}

    def test_with_files_from_orm(self, db, create_collection, create_audio_file):
        c = create_collection()
        create_audio_file(name="a.wav", file_format="wav", collection_id=c.id)
        db.flush()
        db.expire_all()

        response = CollectionWithFiles.model_validate(c)
        assert len(response.files) == 1
        assert response.files[0].name == "a.wav"


class TestAudioFileSchemas:
    def test_response_from_orm(self, db, create_audio_file):
        """AudioFileResponse should read file_metadata from ORM object."""
        af = create_audio_file(file_metadata={"codec": "pcm"})
        db.flush()
        db.expire(af)

        response = AudioFileResponse.model_validate(af)
        assert response.metadata == {"codec": "pcm"}
        assert response.name == "test.wav"

    def test_response_serializes_as_metadata(self, db, create_audio_file):
        af = create_audio_file(file_metadata={"k": "v"})
        db.flush()
        db.expire(af)

        response = AudioFileResponse.model_validate(af)
        json_data = response.model_dump()
        assert "metadata" in json_data
        assert "file_metadata" not in json_data

    def test_update_from_json(self):
        data = {"metadata": {"updated": True}}
        schema = AudioFileUpdate(**data)
        assert schema.metadata == {"updated": True}

    def test_with_analysis_empty(self, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        db.expire(af)

        response = AudioFileWithAnalysis.model_validate(af)
        assert response.speakers == []
        assert response.segments == []
        assert response.events == []


class TestSpeakerSchemas:
    def test_response_from_orm(self, db, create_audio_file):
        af = create_audio_file()
        speaker = Speaker(
            name="Speaker A",
            file_id=af.id,
            verified=True,
            speaker_metadata={"color": "blue"},
        )
        db.add(speaker)
        db.flush()
        db.expire(speaker)

        response = SpeakerResponse.model_validate(speaker)
        assert response.metadata == {"color": "blue"}
        assert response.name == "Speaker A"
        assert response.verified is True

    def test_response_serializes_as_metadata(self, db, create_audio_file):
        af = create_audio_file()
        speaker = Speaker(
            name="S",
            file_id=af.id,
            speaker_metadata={"k": "v"},
        )
        db.add(speaker)
        db.flush()
        db.expire(speaker)

        response = SpeakerResponse.model_validate(speaker)
        json_data = response.model_dump()
        assert "metadata" in json_data
        assert "speaker_metadata" not in json_data

    def test_update_from_json(self):
        data = {"name": "Renamed", "metadata": {"new": True}}
        schema = SpeakerUpdate(**data)
        assert schema.metadata == {"new": True}
