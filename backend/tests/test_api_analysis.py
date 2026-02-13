"""
Tests for Analysis API endpoints.

All analysis endpoints follow the same pattern:
  1. Verify file exists -> 404 if not
  2. Create a Task record in DB
  3. Submit Celery task -> mocked
  4. Return 202 with task_id

Covers: diarize, detect-events, separate, enhance, features,
        cluster-speakers, diarization results, event results.
"""

from datetime import UTC
from unittest.mock import MagicMock, patch

from app.db.models import SoundEvent, Speaker, SpeakerSegment, Task
from app.db.models.emotion_segment import EmotionSegment
from app.db.models.vad_segment import VadSegment


class TestDiarizeEndpoint:
    @patch("workers.gpu_tasks.diarize_audio")
    def test_diarize_success(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file(name="speech.wav")
        db.flush()

        mock_celery.delay.return_value = MagicMock(id="celery-123")

        resp = client.post(
            f"/api/v1/analysis/diarize/{af.id}",
            json={"min_speakers": 2, "max_speakers": 5},
        )
        assert resp.status_code == 202
        data = resp.json()
        assert data["file_id"] == str(af.id)
        assert data["status"] == "pending"
        assert "task_id" in data

    @patch("workers.gpu_tasks.diarize_audio")
    def test_diarize_creates_task_record(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="celery-456")

        resp = client.post(f"/api/v1/analysis/diarize/{af.id}", json={})
        task_id = resp.json()["task_id"]

        task = db.query(Task).filter(Task.id == task_id).first()
        assert task is not None
        assert task.task_type == "diarization"
        assert task.status == "pending"
        assert task.file_id == af.id

    def test_diarize_file_not_found(self, client):
        resp = client.post(
            "/api/v1/analysis/diarize/00000000-0000-0000-0000-000000000000",
            json={},
        )
        assert resp.status_code == 404

    @patch("workers.gpu_tasks.diarize_audio")
    def test_diarize_default_params(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="c1")

        resp = client.post(f"/api/v1/analysis/diarize/{af.id}", json={})
        assert resp.status_code == 202

        task = db.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task.parameters["extract_embeddings"] is True


class TestDetectEventsEndpoint:
    @patch("workers.gpu_tasks.detect_sound_events")
    def test_detect_events_success(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="celery-789")

        resp = client.post(
            f"/api/v1/analysis/detect-events/{af.id}",
            json={"confidence_threshold": 0.5, "use_clap": True},
        )
        assert resp.status_code == 202
        data = resp.json()
        assert data["status"] == "pending"

    @patch("workers.gpu_tasks.detect_sound_events")
    def test_detect_events_custom_categories(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="c2")

        resp = client.post(
            f"/api/v1/analysis/detect-events/{af.id}",
            json={"custom_categories": ["speech", "music", "dog"]},
        )
        assert resp.status_code == 202
        task = db.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task.parameters["custom_categories"] == ["speech", "music", "dog"]

    def test_detect_events_file_not_found(self, client):
        resp = client.post(
            "/api/v1/analysis/detect-events/00000000-0000-0000-0000-000000000000",
            json={},
        )
        assert resp.status_code == 404


class TestSeparateEndpoint:
    @patch("workers.gpu_tasks.separate_sources")
    def test_separate_demucs(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="c3")

        resp = client.post(
            f"/api/v1/analysis/separate/{af.id}",
            json={"model": "demucs", "stems": ["vocals", "drums"]},
        )
        assert resp.status_code == 202

    @patch("workers.gpu_tasks.separate_sources")
    def test_separate_sam_audio(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="c4")

        resp = client.post(
            f"/api/v1/analysis/separate/{af.id}",
            json={"model": "sam_audio", "text_prompt": "extract vocals"},
        )
        assert resp.status_code == 202
        task = db.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task.parameters["text_prompt"] == "extract vocals"

    def test_separate_file_not_found(self, client):
        resp = client.post(
            "/api/v1/analysis/separate/00000000-0000-0000-0000-000000000000",
            json={},
        )
        assert resp.status_code == 404


class TestEnhanceEndpoint:
    @patch("workers.enhance_tasks.enhance_audio")
    def test_enhance_success(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="c5")

        resp = client.post(
            f"/api/v1/analysis/enhance/{af.id}",
            json={"noise_reduction": 0.8, "atten_limit": 50.0},
        )
        assert resp.status_code == 202

    @patch("workers.enhance_tasks.enhance_audio")
    def test_enhance_defaults(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="c6")

        resp = client.post(f"/api/v1/analysis/enhance/{af.id}", json={})
        assert resp.status_code == 202
        task = db.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task.parameters["noise_reduction"] == 1.0

    def test_enhance_file_not_found(self, client):
        resp = client.post(
            "/api/v1/analysis/enhance/00000000-0000-0000-0000-000000000000",
            json={},
        )
        assert resp.status_code == 404


class TestFeatureExtractionEndpoint:
    @patch("workers.cpu_tasks.extract_audio_features")
    def test_features_success(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="c7")

        resp = client.post(
            f"/api/v1/analysis/features/{af.id}",
            json={"features": ["mfcc", "chroma"], "frame_size": 4096},
        )
        assert resp.status_code == 202

    @patch("workers.cpu_tasks.extract_audio_features")
    def test_features_defaults(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="c8")

        resp = client.post(f"/api/v1/analysis/features/{af.id}", json={})
        assert resp.status_code == 202
        task = db.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task.parameters["frame_size"] == 2048
        assert task.parameters["hop_size"] == 1024

    def test_features_file_not_found(self, client):
        resp = client.post(
            "/api/v1/analysis/features/00000000-0000-0000-0000-000000000000",
            json={},
        )
        assert resp.status_code == 404


class TestClusterSpeakersEndpoint:
    @patch("workers.cpu_tasks.cluster_speakers")
    def test_cluster_by_collection(self, mock_celery, client, db, create_collection):
        c = create_collection()
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="c9")

        resp = client.post(
            "/api/v1/analysis/cluster-speakers",
            json={"collection_id": str(c.id), "threshold": 0.75},
        )
        assert resp.status_code == 202
        data = resp.json()
        assert data["status"] == "pending"

    @patch("workers.cpu_tasks.cluster_speakers")
    def test_cluster_by_file_ids(self, mock_celery, client, db, create_audio_file):
        af1 = create_audio_file(name="a.wav")
        af2 = create_audio_file(name="b.wav")
        db.flush()
        mock_celery.delay.return_value = MagicMock(id="c10")

        resp = client.post(
            "/api/v1/analysis/cluster-speakers",
            json={"file_ids": [str(af1.id), str(af2.id)]},
        )
        assert resp.status_code == 202


class TestDiarizationResults:
    def test_results_empty(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()

        resp = client.get(f"/api/v1/analysis/diarization/{af.id}/results")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_segments"] == 0
        assert data["segments"] == []

    def test_results_with_segments(self, client, db, create_audio_file):
        af = create_audio_file()
        speaker = Speaker(name="S1", file_id=af.id)
        db.add(speaker)
        db.flush()

        seg1 = SpeakerSegment(
            file_id=af.id, speaker_id=speaker.id, start_time=0.0, end_time=2.5, confidence=0.9
        )
        seg2 = SpeakerSegment(
            file_id=af.id, speaker_id=speaker.id, start_time=3.0, end_time=5.0, confidence=0.85
        )
        db.add_all([seg1, seg2])
        db.flush()

        resp = client.get(f"/api/v1/analysis/diarization/{af.id}/results")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_segments"] == 2
        assert len(data["segments"]) == 2
        assert data["segments"][0]["speaker_id"] == str(speaker.id)

    def test_results_file_not_found(self, client):
        resp = client.get(
            "/api/v1/analysis/diarization/00000000-0000-0000-0000-000000000000/results"
        )
        assert resp.status_code == 404


class TestEventDetectionResults:
    def test_results_empty(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()

        resp = client.get(f"/api/v1/analysis/events/{af.id}/results")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_events"] == 0

    def test_results_with_events(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()

        event = SoundEvent(
            file_id=af.id,
            label="Speech",
            category="human",
            start_time=1.0,
            end_time=3.0,
            confidence=0.92,
        )
        db.add(event)
        db.flush()

        resp = client.get(f"/api/v1/analysis/events/{af.id}/results")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_events"] == 1
        assert data["events"][0]["label"] == "Speech"
        assert data["events"][0]["confidence"] == 0.92

    def test_results_file_not_found(self, client):
        resp = client.get("/api/v1/analysis/events/00000000-0000-0000-0000-000000000000/results")
        assert resp.status_code == 404


class TestDetectEventsModelRouting:
    """Test that detect-events routes to the correct Celery task based on model."""

    @patch("workers.gpu_tasks.detect_events_beats")
    def test_beats_model_routing(self, mock_celery, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()
        mock_celery.delay.return_value = MagicMock(id="beats-task-1")

        resp = client.post(
            f"/api/v1/analysis/detect-events/{af.id}",
            json={"model": "beats", "confidence_threshold": 0.5},
        )
        assert resp.status_code == 202
        mock_celery.delay.assert_called_once()
        task = db_session.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task.parameters["model"] == "beats"

    @patch("workers.gpu_tasks.detect_events_ast")
    def test_ast_model_routing(self, mock_celery, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()
        mock_celery.delay.return_value = MagicMock(id="ast-task-1")

        resp = client.post(
            f"/api/v1/analysis/detect-events/{af.id}",
            json={"model": "ast", "confidence_threshold": 0.4},
        )
        assert resp.status_code == 202
        mock_celery.delay.assert_called_once()
        task = db_session.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task.parameters["model"] == "ast"

    @patch("workers.gpu_tasks.detect_sound_events")
    def test_yamnet_default_routing(self, mock_celery, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()
        mock_celery.delay.return_value = MagicMock(id="yamnet-task-1")

        resp = client.post(
            f"/api/v1/analysis/detect-events/{af.id}",
            json={},
        )
        assert resp.status_code == 202
        mock_celery.delay.assert_called_once()
        task = db_session.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task.parameters["model"] == "yamnet"

    @patch("workers.gpu_tasks.detect_sound_events")
    def test_invalid_model_falls_back_to_yamnet(
        self, mock_celery, client, db_session, create_audio_file
    ):
        af = create_audio_file()
        db_session.flush()
        mock_celery.delay.return_value = MagicMock(id="fallback-1")

        resp = client.post(
            f"/api/v1/analysis/detect-events/{af.id}",
            json={"model": "nonexistent_model"},
        )
        assert resp.status_code == 202
        task = db_session.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task.parameters["model"] == "yamnet"


class TestEventResultsModelFilter:
    """Test filtering event detection results by model."""

    def test_filter_by_model(self, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()

        # Create events from different models
        yamnet_event = SoundEvent(
            file_id=af.id,
            label="Speech",
            category="human",
            start_time=0.0,
            end_time=1.0,
            confidence=0.9,
            model="yamnet",
        )
        beats_event = SoundEvent(
            file_id=af.id,
            label="Music",
            category="music",
            start_time=1.0,
            end_time=2.0,
            confidence=0.85,
            model="beats",
        )
        db_session.add_all([yamnet_event, beats_event])
        db_session.flush()

        # All events
        resp = client.get(f"/api/v1/analysis/events/{af.id}/results")
        assert resp.json()["total_events"] == 2

        # Filter by beats
        resp = client.get(f"/api/v1/analysis/events/{af.id}/results?model=beats")
        assert resp.json()["total_events"] == 1
        assert resp.json()["events"][0]["model"] == "beats"

        # Filter by yamnet
        resp = client.get(f"/api/v1/analysis/events/{af.id}/results?model=yamnet")
        assert resp.json()["total_events"] == 1
        assert resp.json()["events"][0]["model"] == "yamnet"

    def test_event_results_include_model_field(self, client, db_session, create_audio_file):
        af = create_audio_file()
        event = SoundEvent(
            file_id=af.id,
            label="Dog",
            start_time=0,
            end_time=1,
            confidence=0.8,
            model="ast",
        )
        db_session.add(event)
        db_session.flush()

        resp = client.get(f"/api/v1/analysis/events/{af.id}/results")
        assert resp.json()["events"][0]["model"] == "ast"


class TestDetectEmotionsEndpoint:
    @patch("workers.gpu_tasks.detect_emotions")
    def test_detect_emotions_success(self, mock_celery, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()
        mock_celery.delay.return_value = MagicMock(id="emotion-1")

        resp = client.post(
            f"/api/v1/analysis/detect-emotions/{af.id}",
            json={"use_diarization": True},
        )
        assert resp.status_code == 202
        data = resp.json()
        assert data["file_id"] == str(af.id)
        assert data["status"] == "pending"
        assert "task_id" in data

    @patch("workers.gpu_tasks.detect_emotions")
    def test_detect_emotions_creates_task(self, mock_celery, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()
        mock_celery.delay.return_value = MagicMock(id="emotion-2")

        resp = client.post(
            f"/api/v1/analysis/detect-emotions/{af.id}",
            json={"use_diarization": False},
        )
        task = db_session.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task is not None
        assert task.task_type == "emotion_detection"
        assert task.parameters["use_diarization"] is False

    @patch("workers.gpu_tasks.detect_emotions")
    def test_detect_emotions_default_params(
        self, mock_celery, client, db_session, create_audio_file
    ):
        af = create_audio_file()
        db_session.flush()
        mock_celery.delay.return_value = MagicMock(id="emotion-3")

        resp = client.post(f"/api/v1/analysis/detect-emotions/{af.id}", json={})
        assert resp.status_code == 202
        task = db_session.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task.parameters["use_diarization"] is True

    def test_detect_emotions_file_not_found(self, client):
        resp = client.post(
            "/api/v1/analysis/detect-emotions/00000000-0000-0000-0000-000000000000",
            json={},
        )
        assert resp.status_code == 404


class TestEmotionResults:
    def test_results_empty(self, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()

        resp = client.get(f"/api/v1/analysis/emotions/{af.id}/results")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_segments"] == 0
        assert data["segments"] == []

    def test_results_with_segments(self, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()

        seg = EmotionSegment(
            file_id=af.id,
            start_time=0.0,
            end_time=3.0,
            emotion="happy",
            confidence=0.85,
            scores={"happy": 0.85, "neutral": 0.10, "sad": 0.05},
            model="emotion2vec_plus",
        )
        db_session.add(seg)
        db_session.flush()

        resp = client.get(f"/api/v1/analysis/emotions/{af.id}/results")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_segments"] == 1
        assert data["segments"][0]["emotion"] == "happy"
        assert data["segments"][0]["confidence"] == 0.85
        assert data["segments"][0]["scores"]["happy"] == 0.85
        assert data["segments"][0]["model"] == "emotion2vec_plus"

    def test_results_file_not_found(self, client):
        resp = client.get("/api/v1/analysis/emotions/00000000-0000-0000-0000-000000000000/results")
        assert resp.status_code == 404


class TestVadEndpoint:
    @patch("workers.cpu_tasks.detect_voice_activity")
    def test_vad_success(self, mock_celery, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()
        mock_celery.delay.return_value = MagicMock(id="vad-1")

        resp = client.post(
            f"/api/v1/analysis/vad/{af.id}",
            json={"threshold": 0.6},
        )
        assert resp.status_code == 202
        data = resp.json()
        assert data["file_id"] == str(af.id)
        assert data["status"] == "pending"
        assert "task_id" in data

    @patch("workers.cpu_tasks.detect_voice_activity")
    def test_vad_creates_task(self, mock_celery, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()
        mock_celery.delay.return_value = MagicMock(id="vad-2")

        resp = client.post(
            f"/api/v1/analysis/vad/{af.id}",
            json={"threshold": 0.7, "min_speech_duration_ms": 500},
        )
        task = db_session.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task is not None
        assert task.task_type == "vad"
        assert task.parameters["threshold"] == 0.7
        assert task.parameters["min_speech_duration_ms"] == 500

    @patch("workers.cpu_tasks.detect_voice_activity")
    def test_vad_default_params(self, mock_celery, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()
        mock_celery.delay.return_value = MagicMock(id="vad-3")

        resp = client.post(f"/api/v1/analysis/vad/{af.id}", json={})
        assert resp.status_code == 202
        task = db_session.query(Task).filter(Task.id == resp.json()["task_id"]).first()
        assert task.parameters["threshold"] == 0.5
        assert task.parameters["min_speech_duration_ms"] == 250
        assert task.parameters["min_silence_duration_ms"] == 100

    def test_vad_file_not_found(self, client):
        resp = client.post(
            "/api/v1/analysis/vad/00000000-0000-0000-0000-000000000000",
            json={},
        )
        assert resp.status_code == 404


class TestVadResults:
    def test_results_empty(self, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()

        resp = client.get(f"/api/v1/analysis/vad/{af.id}/results")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_segments"] == 0
        assert data["speech_segments"] == 0
        assert data["silence_segments"] == 0
        assert data["segments"] == []

    def test_results_with_segments(self, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()

        speech = VadSegment(
            file_id=af.id,
            start_time=0.0,
            end_time=2.5,
            confidence=0.95,
            is_speech=True,
            model="silero_vad",
        )
        silence = VadSegment(
            file_id=af.id,
            start_time=2.5,
            end_time=4.0,
            confidence=0.88,
            is_speech=False,
            model="silero_vad",
        )
        db_session.add_all([speech, silence])
        db_session.flush()

        resp = client.get(f"/api/v1/analysis/vad/{af.id}/results")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_segments"] == 2
        assert data["speech_segments"] == 1
        assert data["silence_segments"] == 1
        assert data["segments"][0]["is_speech"] is True
        assert data["segments"][0]["model"] == "silero_vad"

    def test_results_file_not_found(self, client):
        resp = client.get("/api/v1/analysis/vad/00000000-0000-0000-0000-000000000000/results")
        assert resp.status_code == 404


class TestEnhancementResults:
    def test_enhancement_results_empty(self, client, db_session, create_audio_file):
        af = create_audio_file()
        db_session.flush()

        resp = client.get(f"/api/v1/analysis/enhancement/{af.id}/results")
        assert resp.status_code == 200
        assert resp.json() == []

    @patch("app.services.minio_service.minio_service.get_presigned_url")
    def test_enhancement_results_with_completed(
        self, mock_presigned, client, db_session, create_audio_file
    ):
        af = create_audio_file()
        db_session.flush()

        from datetime import datetime

        task = Task(
            file_id=af.id,
            task_type="enhancement",
            status="completed",
            parameters={"noise_reduction": 0.8, "atten_limit": 100.0},
            result={
                "file_id": str(af.id),
                "output_path": "some-task-id/enhanced.wav",
                "filename": "enhanced.wav",
            },
            completed_at=datetime(2025, 1, 1, tzinfo=UTC),
        )
        db_session.add(task)
        db_session.flush()

        mock_presigned.side_effect = [
            "https://minio/exports/enhanced.wav?signed",
            "https://minio/audio/original.wav?signed",
        ]

        resp = client.get(f"/api/v1/analysis/enhancement/{af.id}/results")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["task_id"] == str(task.id)
        assert data[0]["file_id"] == str(af.id)
        assert data[0]["noise_reduction"] == 0.8
        assert "original" in data[0]["stream_urls"]
        assert "enhanced" in data[0]["stream_urls"]
        assert data[0]["completed_at"] is not None

    def test_enhancement_results_file_not_found(self, client):
        resp = client.get(
            "/api/v1/analysis/enhancement/00000000-0000-0000-0000-000000000000/results"
        )
        assert resp.status_code == 404

    @patch("app.services.minio_service.minio_service.client")
    def test_enhancement_delete_success(
        self, mock_minio_client, client, db_session, create_audio_file
    ):
        af = create_audio_file()
        db_session.flush()

        task = Task(
            file_id=af.id,
            task_type="enhancement",
            status="completed",
            parameters={"noise_reduction": 0.5},
            result={
                "file_id": str(af.id),
                "output_path": "task-123/enhanced.wav",
                "filename": "enhanced.wav",
            },
        )
        db_session.add(task)
        db_session.flush()

        resp = client.delete(f"/api/v1/analysis/enhancement/{task.id}")
        assert resp.status_code == 200
        assert "deleted" in resp.json()["message"]

        # Verify task was deleted from DB
        deleted_task = db_session.query(Task).filter(Task.id == task.id).first()
        assert deleted_task is None

    def test_enhancement_delete_not_found(self, client):
        resp = client.delete("/api/v1/analysis/enhancement/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404
