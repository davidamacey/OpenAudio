"""
Tests for Export API endpoints.

Covers: export region, export speaker, export event,
        export collection, download export.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.db.models import AudioFile, Collection, SoundEvent, Speaker, Task


class TestExportRegion:
    @patch("workers.export_tasks.export_region")
    def test_export_region_success(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="exp-1")

        resp = client.post(
            f"/api/v1/export/region/{af.id}?start_time=1.0&end_time=5.0"
        )
        assert resp.status_code == 202
        data = resp.json()
        assert data["status"] == "pending"
        assert "task_id" in data

    @patch("workers.export_tasks.export_region")
    def test_export_region_with_format(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="exp-2")

        resp = client.post(
            f"/api/v1/export/region/{af.id}?start_time=0&end_time=10&format=mp3&sample_rate=48000&bit_depth=24"
        )
        assert resp.status_code == 202

    def test_export_region_invalid_times(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()

        resp = client.post(
            f"/api/v1/export/region/{af.id}?start_time=10.0&end_time=5.0"
        )
        assert resp.status_code == 400

    def test_export_region_invalid_format(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()

        resp = client.post(
            f"/api/v1/export/region/{af.id}?start_time=0&end_time=5&format=midi"
        )
        assert resp.status_code == 400

    def test_export_region_invalid_sample_rate(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()

        resp = client.post(
            f"/api/v1/export/region/{af.id}?start_time=0&end_time=5&sample_rate=12345"
        )
        assert resp.status_code == 400

    def test_export_region_invalid_bit_depth(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()

        resp = client.post(
            f"/api/v1/export/region/{af.id}?start_time=0&end_time=5&bit_depth=7"
        )
        assert resp.status_code == 400

    def test_export_region_file_not_found(self, client):
        resp = client.post(
            "/api/v1/export/region/00000000-0000-0000-0000-000000000000?start_time=0&end_time=5"
        )
        assert resp.status_code == 404


class TestExportSpeaker:
    @patch("workers.export_tasks.export_speaker")
    def test_export_speaker_success(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Alice", file_id=af.id)
        db.add(s)
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="exp-3")

        resp = client.post(f"/api/v1/export/speaker/{s.id}")
        assert resp.status_code == 202
        data = resp.json()
        assert data["speaker_id"] == str(s.id)

    @patch("workers.export_tasks.export_speaker")
    def test_export_speaker_separate_segments(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Alice", file_id=af.id)
        db.add(s)
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="exp-4")

        resp = client.post(
            f"/api/v1/export/speaker/{s.id}?merge_segments=false&format=flac"
        )
        assert resp.status_code == 202

    def test_export_speaker_not_found(self, client):
        resp = client.post(
            "/api/v1/export/speaker/00000000-0000-0000-0000-000000000000"
        )
        assert resp.status_code == 404


class TestExportEvent:
    @patch("workers.export_tasks.export_event")
    def test_export_event_success(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        event = SoundEvent(
            file_id=af.id, label="Speech", start_time=1.0, end_time=3.0
        )
        db.add(event)
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="exp-5")

        resp = client.post(f"/api/v1/export/event/{event.id}")
        assert resp.status_code == 202
        data = resp.json()
        assert data["event_id"] == str(event.id)

    @patch("workers.export_tasks.export_event")
    def test_export_event_with_padding(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        event = SoundEvent(
            file_id=af.id, label="Dog", start_time=5.0, end_time=7.0
        )
        db.add(event)
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="exp-6")

        resp = client.post(f"/api/v1/export/event/{event.id}?padding=1.0")
        assert resp.status_code == 202

    def test_export_event_not_found(self, client):
        resp = client.post(
            "/api/v1/export/event/00000000-0000-0000-0000-000000000000"
        )
        assert resp.status_code == 404


class TestExportCollection:
    @patch("workers.export_tasks.export_collection")
    def test_export_collection_success(self, mock_celery, client, db, create_collection):
        c = create_collection()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="exp-7")

        resp = client.post(f"/api/v1/export/collection/{c.id}")
        assert resp.status_code == 202
        data = resp.json()
        assert data["collection_id"] == str(c.id)

    @patch("workers.export_tasks.export_collection")
    def test_export_collection_without_analysis(self, mock_celery, client, db, create_collection):
        c = create_collection()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="exp-8")

        resp = client.post(
            f"/api/v1/export/collection/{c.id}?include_analysis=false"
        )
        assert resp.status_code == 202

    def test_export_collection_not_found(self, client):
        resp = client.post(
            "/api/v1/export/collection/00000000-0000-0000-0000-000000000000"
        )
        assert resp.status_code == 404


class TestDownloadExport:
    def test_download_task_not_found(self, client):
        resp = client.get(
            "/api/v1/export/download/00000000-0000-0000-0000-000000000000"
        )
        assert resp.status_code == 404

    def test_download_task_not_completed(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="export_region", status="pending", file_id=af.id)
        db.add(task)
        db.flush()

        resp = client.get(f"/api/v1/export/download/{task.id}")
        assert resp.status_code == 400

    def test_download_no_output_path(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(
            task_type="export_region",
            status="completed",
            file_id=af.id,
            result={},
        )
        db.add(task)
        db.flush()

        resp = client.get(f"/api/v1/export/download/{task.id}")
        assert resp.status_code == 500
