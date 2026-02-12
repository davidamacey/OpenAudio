"""
Tests for Plugin API endpoints.

Covers: diarize, detect-events, separate, enhance,
        task status, webhook test, health.
Tests API key authentication in both development mode and with key set.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.db.models import Task


class TestPluginAuth:
    """Test API key verification behavior."""

    def test_no_key_in_dev_mode(self, client):
        """When PLUGIN_API_KEY is not set, requests pass without key."""
        resp = client.get("/api/v1/plugin/health")
        assert resp.status_code == 200

    @patch("app.api.v1.plugin.settings")
    def test_valid_key(self, mock_settings, client):
        mock_settings.PLUGIN_API_KEY = "test-secret-key"

        resp = client.get(
            "/api/v1/plugin/health",
            headers={"X-API-Key": "test-secret-key"},
        )
        assert resp.status_code == 200

    @patch("app.api.v1.plugin.settings")
    def test_invalid_key_rejected(self, mock_settings, client):
        mock_settings.PLUGIN_API_KEY = "test-secret-key"

        resp = client.get(
            "/api/v1/plugin/health",
            headers={"X-API-Key": "wrong-key"},
        )
        assert resp.status_code == 401

    @patch("app.api.v1.plugin.settings")
    def test_missing_key_rejected(self, mock_settings, client):
        mock_settings.PLUGIN_API_KEY = "test-secret-key"

        resp = client.get("/api/v1/plugin/health")
        assert resp.status_code == 401


class TestPluginHealth:
    def test_health_check(self, client):
        resp = client.get("/api/v1/plugin/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"
        assert data["api_version"] == "1.0.0"
        assert "diarization" in data["services"]
        assert "separation" in data["services"]


class TestPluginDiarize:
    @patch("workers.download_tasks.download_file")
    def test_diarize_success(self, mock_celery, client, db):
        mock_celery.delay.return_value = MagicMock(id="plugin-1")

        resp = client.post(
            "/api/v1/plugin/diarize",
            params={
                "audio_url": "https://example.com/audio.wav",
                "callback_url": "https://example.com/callback",
                "min_speakers": 2,
                "max_speakers": 5,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "pending"
        assert "task_id" in data

    @patch("workers.download_tasks.download_file")
    def test_diarize_creates_task(self, mock_celery, client, db):
        mock_celery.delay.return_value = MagicMock(id="plugin-2")

        resp = client.post(
            "/api/v1/plugin/diarize",
            params={"audio_url": "https://example.com/audio.wav"},
        )
        task_id = resp.json()["task_id"]

        task = db.query(Task).filter(Task.id == task_id).first()
        assert task is not None
        assert task.task_type == "plugin_diarization"
        assert task.parameters["audio_url"] == "https://example.com/audio.wav"


class TestPluginDetectEvents:
    @patch("workers.download_tasks.download_file")
    def test_detect_events_success(self, mock_celery, client, db):
        mock_celery.delay.return_value = MagicMock(id="plugin-3")

        resp = client.post(
            "/api/v1/plugin/detect-events",
            params={
                "audio_url": "https://example.com/audio.wav",
                "confidence_threshold": 0.5,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "pending"

    @patch("workers.download_tasks.download_file")
    def test_detect_events_with_categories(self, mock_celery, client, db):
        mock_celery.delay.return_value = MagicMock(id="plugin-4")

        resp = client.post(
            "/api/v1/plugin/detect-events",
            params={
                "audio_url": "https://example.com/audio.wav",
                "custom_categories": ["speech", "music"],
            },
        )
        assert resp.status_code == 200


class TestPluginSeparate:
    @patch("workers.download_tasks.download_file")
    def test_separate_demucs(self, mock_celery, client, db):
        mock_celery.delay.return_value = MagicMock(id="plugin-5")

        resp = client.post(
            "/api/v1/plugin/separate",
            params={
                "audio_url": "https://example.com/audio.wav",
                "model": "demucs",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "pending"

    @patch("workers.download_tasks.download_file")
    def test_separate_sam_audio(self, mock_celery, client, db):
        mock_celery.delay.return_value = MagicMock(id="plugin-6")

        resp = client.post(
            "/api/v1/plugin/separate",
            params={
                "audio_url": "https://example.com/audio.wav",
                "model": "sam_audio",
                "text_prompt": "extract speech",
            },
        )
        assert resp.status_code == 200


class TestPluginEnhance:
    @patch("workers.download_tasks.download_file")
    def test_enhance_success(self, mock_celery, client, db):
        mock_celery.delay.return_value = MagicMock(id="plugin-7")

        resp = client.post(
            "/api/v1/plugin/enhance",
            params={
                "audio_url": "https://example.com/audio.wav",
                "noise_reduction": 0.8,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "pending"


class TestPluginTaskStatus:
    def test_status_pending(self, client, db):
        task = Task(
            task_type="plugin_diarization",
            status="pending",
            parameters={"audio_url": "https://example.com/audio.wav"},
        )
        db.add(task)
        db.flush()

        resp = client.get(f"/api/v1/plugin/status/{task.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "pending"

    def test_status_completed_with_result(self, client, db):
        task = Task(
            task_type="plugin_diarization",
            status="completed",
            result={"speakers": 3},
        )
        db.add(task)
        db.flush()

        resp = client.get(f"/api/v1/plugin/status/{task.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "completed"
        assert data["result"] == {"speakers": 3}

    def test_status_failed_with_error(self, client, db):
        task = Task(
            task_type="plugin_diarization",
            status="failed",
            error="Model not found",
        )
        db.add(task)
        db.flush()

        resp = client.get(f"/api/v1/plugin/status/{task.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "failed"
        assert data["error"] == "Model not found"

    def test_status_not_found(self, client):
        resp = client.get(
            "/api/v1/plugin/status/00000000-0000-0000-0000-000000000000"
        )
        assert resp.status_code == 404


class TestPluginWebhook:
    @patch("httpx.AsyncClient.post")
    def test_webhook_test_success(self, mock_post, client):
        mock_response = MagicMock()
        mock_response.is_success = True
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        resp = client.post(
            "/api/v1/plugin/webhook/test",
            params={"callback_url": "https://example.com/webhook"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "success" in data
