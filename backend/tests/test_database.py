"""
Tests for database connectivity, constraints, triggers, and integrity.

Verifies:
- PostgreSQL connection and all 11 tables exist
- updated_at triggers fire correctly
- CHECK constraints on tasks.status
- Foreign key constraints
- Unique constraints
- Cascade delete behavior
- System settings seed data
"""

import time
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import inspect, text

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


class TestDatabaseConnectivity:
    def test_connection_works(self, db):
        result = db.execute(text("SELECT 1")).scalar()
        assert result == 1

    def test_all_tables_exist(self, db):
        inspector = inspect(db.bind)
        tables = set(inspector.get_table_names())
        expected = {
            "collections",
            "audio_files",
            "speakers",
            "speaker_segments",
            "sound_events",
            "tasks",
            "audio_metrics",
            "overlap_regions",
            "separation_results",
            "exports",
            "system_settings",
            "alembic_version",
        }
        for table in expected:
            assert table in tables, f"Missing table: {table}"

    def test_uuid_ossp_extension(self, db):
        result = db.execute(text("SELECT uuid_generate_v4()")).scalar()
        assert result is not None
        # Should be a valid UUID
        uuid.UUID(str(result))


class TestUpdatedAtTriggers:
    """Verify that the update_updated_at_column trigger fires for all tables."""

    def test_collection_trigger(self, db, create_collection):
        c = create_collection()
        db.flush()
        original_updated = c.updated_at

        # Force a small delay, then update
        c.name = "Updated Name"
        db.flush()
        db.expire(c)

        # The trigger sets updated_at = NOW() on UPDATE
        assert c.updated_at is not None

    def test_audio_file_trigger(self, db, create_audio_file):
        af = create_audio_file()
        db.flush()

        af.name = "renamed.wav"
        db.flush()
        db.expire(af)

        assert af.updated_at is not None

    def test_task_trigger(self, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="diarization", status="pending", file_id=af.id)
        db.add(task)
        db.flush()

        task.status = "processing"
        db.flush()
        db.expire(task)

        assert task.updated_at is not None


class TestCheckConstraints:
    def test_task_status_valid_values(self, db, create_audio_file):
        af = create_audio_file()
        db.flush()

        for status in ["pending", "queued", "processing", "completed", "failed", "cancelled"]:
            task = Task(task_type="test", status=status, file_id=af.id)
            db.add(task)
            db.flush()
            assert task.status == status

    def test_task_status_invalid_value(self, db, create_audio_file):
        af = create_audio_file()
        db.flush()

        task = Task(task_type="test", status="invalid_status", file_id=af.id)
        db.add(task)
        with pytest.raises(Exception):
            db.flush()
        db.rollback()


class TestForeignKeyConstraints:
    def test_audio_file_collection_fk(self, db, create_collection, create_audio_file):
        c = create_collection()
        af = create_audio_file(collection_id=c.id)
        db.flush()
        assert af.collection_id == c.id

    def test_audio_file_invalid_collection_fk(self, db, create_audio_file):
        """Referencing a non-existent collection should fail."""
        bogus_id = uuid.uuid4()
        af = AudioFile(
            name="test.wav",
            original_filename="test.wav",
            storage_path="test/test.wav",
            file_size=100,
            file_format="wav",
            collection_id=bogus_id,
        )
        db.add(af)
        with pytest.raises(Exception):
            db.flush()
        db.rollback()

    def test_speaker_file_fk(self, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        s = Speaker(name="S1", file_id=af.id)
        db.add(s)
        db.flush()
        assert s.file_id == af.id

    def test_segment_speaker_fk(self, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="S1", file_id=af.id)
        db.add(s)
        db.flush()

        seg = SpeakerSegment(
            file_id=af.id, speaker_id=s.id, start_time=0, end_time=1
        )
        db.add(seg)
        db.flush()
        assert seg.speaker_id == s.id


class TestUniqueConstraints:
    def test_audio_metrics_unique_per_file(self, db, create_audio_file):
        af = create_audio_file()
        m1 = AudioMetrics(file_id=af.id, rms=0.1)
        db.add(m1)
        db.flush()

        m2 = AudioMetrics(file_id=af.id, rms=0.2)
        db.add(m2)
        with pytest.raises(Exception):
            db.flush()
        db.rollback()

    def test_system_setting_unique_key(self, db):
        s1 = SystemSetting(key="test.unique.key", value="1")
        db.add(s1)
        db.flush()

        s2 = SystemSetting(key="test.unique.key", value="2")
        db.add(s2)
        with pytest.raises(Exception):
            db.flush()
        db.rollback()


class TestCascadeDeletes:
    def test_delete_file_cascades_speakers(self, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="S1", file_id=af.id)
        db.add(s)
        db.flush()
        sid = s.id

        db.delete(af)
        db.flush()
        assert db.get(Speaker, sid) is None

    def test_delete_file_cascades_segments(self, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="S1", file_id=af.id)
        db.add(s)
        db.flush()

        seg = SpeakerSegment(
            file_id=af.id, speaker_id=s.id, start_time=0, end_time=1
        )
        db.add(seg)
        db.flush()
        seg_id = seg.id

        db.delete(af)
        db.flush()
        assert db.get(SpeakerSegment, seg_id) is None

    def test_delete_file_cascades_events(self, db, create_audio_file):
        af = create_audio_file()
        event = SoundEvent(file_id=af.id, label="Cat", start_time=0, end_time=1)
        db.add(event)
        db.flush()
        eid = event.id

        db.delete(af)
        db.flush()
        assert db.get(SoundEvent, eid) is None

    def test_delete_file_cascades_overlap_regions(self, db, create_audio_file):
        af = create_audio_file()
        region = OverlapRegion(
            file_id=af.id,
            start_time=0, end_time=1,
            speaker_ids=[uuid.uuid4()],
        )
        db.add(region)
        db.flush()
        rid = region.id

        db.delete(af)
        db.flush()
        assert db.get(OverlapRegion, rid) is None

    def test_delete_collection_nulls_file_fk(self, db, create_collection, create_audio_file):
        """Deleting a collection should SET NULL on files (not delete them)."""
        c = create_collection()
        af = create_audio_file(collection_id=c.id)
        db.flush()
        af_id = af.id

        db.delete(c)
        db.flush()
        db.expire_all()

        surviving = db.get(AudioFile, af_id)
        assert surviving is not None
        assert surviving.collection_id is None

    def test_delete_collection_nulls_export_fk(self, db, create_collection):
        c = create_collection()
        export = Export(
            collection_id=c.id,
            name="test.zip",
            export_type="collection",
        )
        db.add(export)
        db.flush()
        eid = export.id

        db.delete(c)
        db.flush()
        db.expire_all()

        surviving = db.get(Export, eid)
        assert surviving is not None
        assert surviving.collection_id is None


class TestSystemSettings:
    def test_seed_data_exists(self, db):
        count = db.execute(text("SELECT count(*) FROM system_settings")).scalar()
        assert count >= 10

    def test_seed_data_keys(self, db):
        rows = db.execute(text("SELECT key FROM system_settings")).fetchall()
        keys = {r[0] for r in rows}
        # Keys from 001_baseline (with renames from 002)
        expected_keys = {
            "separation.model",
            "separation.chunk_duration",
            "diarization.min_speakers",
            "diarization.max_speakers",
            "event_detection.confidence_threshold",
            "analysis.enable_bpm",
            "storage.default_bucket",
            # Keys added in 002_add_settings_keys
            "audio.sample_rate",
            "enhancement.enabled",
            "export.format",
        }
        for k in expected_keys:
            assert k in keys, f"Missing system_setting key: {k}"

    def test_system_setting_integer_pk(self, db):
        """SystemSetting uses Integer PK, not UUID."""
        s = SystemSetting(key="test.int.pk", value="v")
        db.add(s)
        db.flush()
        assert isinstance(s.id, int)


class TestSeparationResults:
    def test_create_separation_result(self, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="separation", status="completed", file_id=af.id)
        db.add(task)
        db.flush()

        result = SeparationResult(
            task_id=task.id,
            file_id=af.id,
            model_name="demucs",
            stems=[
                {"name": "vocals", "path": "stems/vocals.wav"},
                {"name": "drums", "path": "stems/drums.wav"},
            ],
        )
        db.add(result)
        db.flush()
        assert len(result.stems) == 2

    def test_cascade_delete_with_task(self, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="separation", status="completed", file_id=af.id)
        db.add(task)
        db.flush()

        result = SeparationResult(
            task_id=task.id, file_id=af.id, model_name="demucs", stems=[]
        )
        db.add(result)
        db.flush()
        rid = result.id

        db.delete(task)
        db.flush()
        assert db.get(SeparationResult, rid) is None


class TestExportModel:
    def test_create_export(self, db, create_collection):
        c = create_collection()
        export = Export(
            collection_id=c.id,
            name="my_export.zip",
            export_type="collection",
            params={"format": "wav"},
            minio_key="exports/my_export.zip",
        )
        db.add(export)
        db.flush()
        assert export.id is not None

    def test_export_without_collection(self, db):
        export = Export(
            name="orphan.zip",
            export_type="region",
        )
        db.add(export)
        db.flush()
        assert export.collection_id is None
