"""
Tests for Tasks API endpoints.

Covers: list, get status, cancel, retry, delete, stats summary.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.db.models import AudioFile, Task


class TestListTasks:
    def test_list_empty(self, client):
        resp = client.get("/api/v1/tasks/")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_list_with_tasks(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        t1 = Task(task_type="diarization", status="pending", file_id=af.id)
        t2 = Task(task_type="separation", status="completed", file_id=af.id)
        db.add_all([t1, t2])
        db.flush()

        resp = client.get("/api/v1/tasks/")
        assert resp.status_code == 200
        assert len(resp.json()) >= 2

    def test_filter_by_status(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        t1 = Task(task_type="diarization", status="pending", file_id=af.id)
        t2 = Task(task_type="separation", status="completed", file_id=af.id)
        db.add_all([t1, t2])
        db.flush()

        resp = client.get("/api/v1/tasks/?status_filter=pending")
        assert resp.status_code == 200
        for t in resp.json():
            assert t["status"] == "pending"

    def test_filter_by_type(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        t1 = Task(task_type="diarization", status="pending", file_id=af.id)
        t2 = Task(task_type="separation", status="pending", file_id=af.id)
        db.add_all([t1, t2])
        db.flush()

        resp = client.get("/api/v1/tasks/?task_type=diarization")
        assert resp.status_code == 200
        for t in resp.json():
            assert t["task_type"] == "diarization"

    def test_filter_by_file_id(self, client, db, create_audio_file):
        af1 = create_audio_file(name="a.wav")
        af2 = create_audio_file(name="b.wav")
        db.flush()
        t1 = Task(task_type="diarization", status="pending", file_id=af1.id)
        t2 = Task(task_type="diarization", status="pending", file_id=af2.id)
        db.add_all([t1, t2])
        db.flush()

        resp = client.get(f"/api/v1/tasks/?file_id={af1.id}")
        assert resp.status_code == 200
        for t in resp.json():
            assert t["file_id"] == str(af1.id)

    def test_pagination(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        for i in range(5):
            db.add(Task(task_type="diarization", status="pending", file_id=af.id))
        db.flush()

        resp = client.get("/api/v1/tasks/?skip=2&limit=2")
        assert resp.status_code == 200
        assert len(resp.json()) == 2


class TestGetTaskStatus:
    def test_get_task(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="diarization", status="pending", file_id=af.id)
        db.add(task)
        db.flush()

        resp = client.get(f"/api/v1/tasks/{task.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["task_type"] == "diarization"
        assert data["status"] == "pending"
        assert data["file_id"] == str(af.id)

    def test_get_task_not_found(self, client):
        resp = client.get("/api/v1/tasks/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404

    def test_get_task_with_error(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(
            task_type="diarization",
            status="failed",
            file_id=af.id,
            error="Out of memory",
        )
        db.add(task)
        db.flush()

        resp = client.get(f"/api/v1/tasks/{task.id}")
        assert resp.status_code == 200
        assert resp.json()["error"] == "Out of memory"

    def test_get_task_with_result(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(
            task_type="diarization",
            status="completed",
            file_id=af.id,
            result={"speakers": 3, "segments": 45},
        )
        db.add(task)
        db.flush()

        resp = client.get(f"/api/v1/tasks/{task.id}")
        assert resp.status_code == 200
        assert resp.json()["result"] == {"speakers": 3, "segments": 45}


class TestCancelTask:
    def test_cancel_pending(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="diarization", status="pending", file_id=af.id)
        db.add(task)
        db.flush()

        resp = client.post(f"/api/v1/tasks/{task.id}/cancel")
        assert resp.status_code == 200
        assert resp.json()["status"] == "cancelled"

    @patch("app.core.celery.celery_app")
    def test_cancel_processing_revokes_celery(self, mock_celery_app, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(
            task_type="diarization",
            status="processing",
            file_id=af.id,
            celery_task_id="celery-xyz",
        )
        db.add(task)
        db.flush()

        resp = client.post(f"/api/v1/tasks/{task.id}/cancel")
        assert resp.status_code == 200

    def test_cancel_completed_fails(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="diarization", status="completed", file_id=af.id)
        db.add(task)
        db.flush()

        resp = client.post(f"/api/v1/tasks/{task.id}/cancel")
        assert resp.status_code == 400

    def test_cancel_already_cancelled_fails(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="diarization", status="cancelled", file_id=af.id)
        db.add(task)
        db.flush()

        resp = client.post(f"/api/v1/tasks/{task.id}/cancel")
        assert resp.status_code == 400

    def test_cancel_not_found(self, client):
        resp = client.post(
            "/api/v1/tasks/00000000-0000-0000-0000-000000000000/cancel"
        )
        assert resp.status_code == 404


class TestRetryTask:
    @patch("workers.gpu_tasks.diarize_audio")
    def test_retry_failed_diarization(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(
            task_type="diarization",
            status="failed",
            file_id=af.id,
            error="timeout",
            parameters={"min_speakers": 2, "max_speakers": 5},
        )
        db.add(task)
        db.flush()

        mock_celery.delay.return_value = MagicMock(id="retry-1")

        resp = client.post(f"/api/v1/tasks/{task.id}/retry")
        assert resp.status_code == 202
        assert resp.json()["status"] == "pending"

    def test_retry_non_failed_task(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="diarization", status="pending", file_id=af.id)
        db.add(task)
        db.flush()

        resp = client.post(f"/api/v1/tasks/{task.id}/retry")
        assert resp.status_code == 400

    def test_retry_not_found(self, client):
        resp = client.post(
            "/api/v1/tasks/00000000-0000-0000-0000-000000000000/retry"
        )
        assert resp.status_code == 404


class TestDeleteTask:
    def test_delete_completed(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="diarization", status="completed", file_id=af.id)
        db.add(task)
        db.flush()
        tid = task.id

        resp = client.delete(f"/api/v1/tasks/{tid}")
        assert resp.status_code == 204

        resp = client.get(f"/api/v1/tasks/{tid}")
        assert resp.status_code == 404

    def test_delete_failed(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="diarization", status="failed", file_id=af.id)
        db.add(task)
        db.flush()

        resp = client.delete(f"/api/v1/tasks/{task.id}")
        assert resp.status_code == 204

    def test_delete_cancelled(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="diarization", status="cancelled", file_id=af.id)
        db.add(task)
        db.flush()

        resp = client.delete(f"/api/v1/tasks/{task.id}")
        assert resp.status_code == 204

    def test_delete_pending_fails(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="diarization", status="pending", file_id=af.id)
        db.add(task)
        db.flush()

        resp = client.delete(f"/api/v1/tasks/{task.id}")
        assert resp.status_code == 400

    def test_delete_processing_fails(self, client, db, create_audio_file):
        af = create_audio_file()
        task = Task(task_type="diarization", status="processing", file_id=af.id)
        db.add(task)
        db.flush()

        resp = client.delete(f"/api/v1/tasks/{task.id}")
        assert resp.status_code == 400

    def test_delete_not_found(self, client):
        resp = client.delete(
            "/api/v1/tasks/00000000-0000-0000-0000-000000000000"
        )
        assert resp.status_code == 404


class TestTaskStats:
    def test_stats_empty(self, client):
        resp = client.get("/api/v1/tasks/stats/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert "by_status" in data
        assert "by_type" in data
        assert "total" in data
        assert "recent" in data

    def test_stats_with_tasks(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        db.add_all([
            Task(task_type="diarization", status="pending", file_id=af.id),
            Task(task_type="diarization", status="completed", file_id=af.id),
            Task(task_type="separation", status="pending", file_id=af.id),
        ])
        db.flush()

        resp = client.get("/api/v1/tasks/stats/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 3
        assert "pending" in data["by_status"]
        assert "diarization" in data["by_type"]
        assert len(data["recent"]) >= 3
