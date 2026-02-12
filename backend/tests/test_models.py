"""
Tests for ORM models — verifies all 11 models can be created, persisted,
queried, and that relationships and cascades behave correctly.
"""

import uuid

import pytest
from sqlalchemy import text

from app.db.models import (
    AudioFile,
    AudioMetrics,
    Collection,
    Export,
    OverlapRegion,
    SeparationResult,
    SoundEvent,
    Speaker,
    SpeakerSegment,
    SystemSetting,
    Task,
)


class TestCollectionModel:
    def test_create(self, db, create_collection):
        c = create_collection(name="My Collection", description="desc")
        assert c.id is not None
        assert c.name == "My Collection"
        assert c.created_at is not None

    def test_metadata_column(self, db, create_collection):
        c = create_collection(collection_metadata={"key": "value"})
        db.flush()
        fetched = db.get(Collection, c.id)
        assert fetched.collection_metadata == {"key": "value"}

    def test_file_count_property(self, db, create_collection, create_audio_file):
        c = create_collection()
        assert c.file_count == 0
        create_audio_file(collection_id=c.id)
        db.flush()
        db.expire(c)
        assert c.file_count == 1


class TestAudioFileModel:
    def test_create(self, db, create_audio_file):
        af = create_audio_file(
            name="speech.wav",
            duration=10.5,
            sample_rate=16000,
            channels=1,
        )
        assert af.id is not None
        assert af.duration == 10.5

    def test_file_metadata(self, db, create_audio_file):
        af = create_audio_file(file_metadata={"source": "mic"})
        db.flush()
        fetched = db.get(AudioFile, af.id)
        assert fetched.file_metadata == {"source": "mic"}

    def test_collection_relationship(self, db, create_collection, create_audio_file):
        c = create_collection()
        af = create_audio_file(collection_id=c.id)
        db.flush()
        db.expire_all()
        assert af.collection.id == c.id
        assert af.id in [f.id for f in c.files]

    def test_detach_from_collection_no_delete(self, db, create_collection, create_audio_file):
        """Removing a file from a collection should NOT delete the file (cascade=save-update,merge)."""
        c = create_collection()
        af = create_audio_file(collection_id=c.id)
        db.flush()

        af.collection_id = None
        db.flush()
        db.expire_all()

        assert db.get(AudioFile, af.id) is not None
        assert af.collection_id is None


class TestSpeakerModel:
    def test_create(self, db, create_audio_file):
        af = create_audio_file()
        speaker = Speaker(name="Speaker 1", file_id=af.id, verified=False)
        db.add(speaker)
        db.flush()
        assert speaker.id is not None
        assert speaker.has_embedding is False

    def test_embedding(self, db, create_audio_file):
        af = create_audio_file()
        embedding = [0.1] * 256
        speaker = Speaker(
            name="Speaker 2",
            file_id=af.id,
            embedding=embedding,
            embedding_model="wespeaker",
        )
        db.add(speaker)
        db.flush()
        db.expire(speaker)
        assert speaker.has_embedding is True
        assert len(speaker.embedding) == 256

    def test_collection_relationship(self, db, create_collection, create_audio_file):
        c = create_collection()
        af = create_audio_file(collection_id=c.id)
        speaker = Speaker(name="S1", file_id=af.id, collection_id=c.id)
        db.add(speaker)
        db.flush()
        db.expire_all()
        assert speaker.id in [s.id for s in c.speakers]


class TestSpeakerSegmentModel:
    def test_create(self, db, create_audio_file):
        af = create_audio_file()
        speaker = Speaker(name="S1", file_id=af.id)
        db.add(speaker)
        db.flush()

        seg = SpeakerSegment(
            file_id=af.id,
            speaker_id=speaker.id,
            start_time=0.0,
            end_time=5.0,
            confidence=0.95,
            is_overlap=False,
        )
        db.add(seg)
        db.flush()
        assert seg.duration == 5.0

    def test_cascade_delete_with_file(self, db, create_audio_file):
        af = create_audio_file()
        speaker = Speaker(name="S1", file_id=af.id)
        db.add(speaker)
        db.flush()
        seg = SpeakerSegment(
            file_id=af.id, speaker_id=speaker.id, start_time=0, end_time=1
        )
        db.add(seg)
        db.flush()
        seg_id = seg.id

        db.delete(af)
        db.flush()
        assert db.get(SpeakerSegment, seg_id) is None


class TestSoundEventModel:
    def test_create(self, db, create_audio_file):
        af = create_audio_file()
        event = SoundEvent(
            file_id=af.id,
            label="Speech",
            category="human",
            start_time=1.0,
            end_time=3.5,
            confidence=0.88,
        )
        db.add(event)
        db.flush()
        assert event.duration == 2.5

    def test_cascade_delete_with_file(self, db, create_audio_file):
        af = create_audio_file()
        event = SoundEvent(
            file_id=af.id, label="Cat", start_time=0, end_time=1
        )
        db.add(event)
        db.flush()
        event_id = event.id

        db.delete(af)
        db.flush()
        assert db.get(SoundEvent, event_id) is None


class TestTaskModel:
    def test_create(self, db, create_audio_file):
        af = create_audio_file()
        task = Task(
            task_type="diarization",
            status="pending",
            file_id=af.id,
        )
        db.add(task)
        db.flush()
        assert task.is_pending is True
        assert task.is_processing is False

    def test_status_transitions(self, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="separation", file_id=af.id)
        db.add(task)
        db.flush()

        task.status = "processing"
        db.flush()
        assert task.is_processing is True

        task.status = "completed"
        db.flush()
        assert task.is_completed is True
        assert task.is_finished is True


class TestAudioMetricsModel:
    def test_create(self, db, create_audio_file):
        af = create_audio_file()
        metrics = AudioMetrics(
            file_id=af.id,
            rms=0.05,
            peak=0.9,
            lufs=-14.0,
            tempo=120.0,
            beat_count=240,
        )
        db.add(metrics)
        db.flush()
        assert metrics.rms == 0.05

    def test_unique_per_file(self, db, create_audio_file):
        af = create_audio_file()
        m1 = AudioMetrics(file_id=af.id, rms=0.1)
        db.add(m1)
        db.flush()

        m2 = AudioMetrics(file_id=af.id, rms=0.2)
        db.add(m2)
        with pytest.raises(Exception):
            db.flush()
        db.rollback()


class TestOverlapRegionModel:
    def test_create(self, db, create_audio_file):
        af = create_audio_file()
        s1_id = uuid.uuid4()
        s2_id = uuid.uuid4()
        region = OverlapRegion(
            file_id=af.id,
            start_time=5.0,
            end_time=7.5,
            speaker_ids=[s1_id, s2_id],
        )
        db.add(region)
        db.flush()
        assert len(region.speaker_ids) == 2

    def test_cascade_delete_with_file(self, db, create_audio_file):
        af = create_audio_file()
        region = OverlapRegion(
            file_id=af.id,
            start_time=0,
            end_time=1,
            speaker_ids=[uuid.uuid4()],
        )
        db.add(region)
        db.flush()
        region_id = region.id

        db.delete(af)
        db.flush()
        assert db.get(OverlapRegion, region_id) is None


class TestSeparationResultModel:
    def test_create(self, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="separation", file_id=af.id)
        db.add(task)
        db.flush()

        result = SeparationResult(
            task_id=task.id,
            file_id=af.id,
            model_name="sam_audio_base",
            stems=[{"name": "vocals", "path": "stems/vocals.wav"}],
        )
        db.add(result)
        db.flush()
        assert result.model_name == "sam_audio_base"
        assert len(result.stems) == 1

    def test_relationships(self, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="separation", file_id=af.id)
        db.add(task)
        db.flush()

        result = SeparationResult(
            task_id=task.id,
            file_id=af.id,
            model_name="demucs",
            stems=[],
        )
        db.add(result)
        db.flush()
        db.expire_all()

        assert result.task.id == task.id
        assert result.file.id == af.id
        assert result.id in [r.id for r in task.separation_results]
        assert result.id in [r.id for r in af.separation_results]


class TestExportModel:
    def test_create(self, db, create_collection):
        c = create_collection()
        export = Export(
            collection_id=c.id,
            name="my_export.zip",
            export_type="collection",
            params={"format": "wav", "sample_rate": 44100},
            minio_key="exports/my_export.zip",
        )
        db.add(export)
        db.flush()
        assert export.id is not None
        assert export.export_type == "collection"

    def test_collection_set_null_on_delete(self, db, create_collection):
        c = create_collection()
        export = Export(
            collection_id=c.id,
            name="export.zip",
            export_type="region",
        )
        db.add(export)
        db.flush()
        export_id = export.id

        # Delete collection — export should survive with NULL collection_id
        db.delete(c)
        db.flush()
        db.expire_all()

        surviving = db.get(Export, export_id)
        assert surviving is not None
        assert surviving.collection_id is None


class TestSystemSettingModel:
    def test_seed_data_exists(self, db):
        """System settings should be seeded by the migration."""
        count = db.execute(text("SELECT count(*) FROM system_settings")).scalar()
        assert count >= 10

    def test_create(self, db):
        setting = SystemSetting(
            key="test.setting",
            value="42",
            description="A test setting",
        )
        db.add(setting)
        db.flush()
        assert setting.id is not None
        assert isinstance(setting.id, int)

    def test_unique_key(self, db):
        s1 = SystemSetting(key="unique.key", value="1")
        db.add(s1)
        db.flush()

        s2 = SystemSetting(key="unique.key", value="2")
        db.add(s2)
        with pytest.raises(Exception):
            db.flush()
        db.rollback()
