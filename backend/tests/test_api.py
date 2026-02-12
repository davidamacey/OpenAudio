"""
Tests for API endpoints — verifies collections and files CRUD via HTTP,
including file upload with real sample audio files.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.db.models import AudioFile, Collection


class TestCollectionsAPI:
    def test_create_collection(self, client):
        resp = client.post(
            "/api/v1/collections/",
            json={"name": "API Test", "description": "test", "metadata": {"x": 1}},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "API Test"
        assert data["metadata"] == {"x": 1}
        assert "id" in data

    def test_create_collection_minimal(self, client):
        resp = client.post("/api/v1/collections/", json={"name": "Minimal"})
        assert resp.status_code == 201
        assert resp.json()["name"] == "Minimal"

    def test_create_collection_validation(self, client):
        resp = client.post("/api/v1/collections/", json={"name": ""})
        assert resp.status_code == 422

    def test_list_collections(self, client):
        client.post("/api/v1/collections/", json={"name": "A"})
        client.post("/api/v1/collections/", json={"name": "B"})
        resp = client.get("/api/v1/collections/")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 2

    def test_get_collection(self, client):
        create_resp = client.post("/api/v1/collections/", json={"name": "GetMe"})
        cid = create_resp.json()["id"]
        resp = client.get(f"/api/v1/collections/{cid}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "GetMe"
        assert "files" in resp.json()

    def test_get_collection_not_found(self, client):
        resp = client.get("/api/v1/collections/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404

    def test_update_collection(self, client):
        create_resp = client.post("/api/v1/collections/", json={"name": "Before"})
        cid = create_resp.json()["id"]
        resp = client.put(
            f"/api/v1/collections/{cid}",
            json={"name": "After", "metadata": {"updated": True}},
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "After"
        assert resp.json()["metadata"] == {"updated": True}

    def test_delete_collection(self, client):
        create_resp = client.post("/api/v1/collections/", json={"name": "Delete Me"})
        cid = create_resp.json()["id"]
        resp = client.delete(f"/api/v1/collections/{cid}")
        assert resp.status_code == 204

        resp = client.get(f"/api/v1/collections/{cid}")
        assert resp.status_code == 404


class TestFilesAPI:
    def test_list_files_empty(self, client):
        resp = client.get("/api/v1/files/")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    @patch("app.api.v1.files.minio_service")
    def test_upload_file(self, mock_minio, client, sample_wav):
        """Upload a real sample WAV file through the API."""
        mock_minio.upload_file.return_value = f"audio/{sample_wav.name}"

        with open(sample_wav, "rb") as f:
            resp = client.post(
                "/api/v1/files/",
                files={"file": (sample_wav.name, f, "audio/wav")},
            )

        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["name"] == sample_wav.name
        assert data["file_format"] == "wav"
        assert data["file_size"] > 0
        assert "metadata" in data
        assert "file_metadata" not in data

    @patch("app.api.v1.files.minio_service")
    def test_upload_file_to_collection(self, mock_minio, client, sample_wav):
        mock_minio.upload_file.return_value = f"audio/{sample_wav.name}"

        # Create collection first
        coll_resp = client.post("/api/v1/collections/", json={"name": "Upload Target"})
        cid = coll_resp.json()["id"]

        with open(sample_wav, "rb") as f:
            resp = client.post(
                "/api/v1/files/",
                files={"file": (sample_wav.name, f, "audio/wav")},
                data={"collection_id": cid, "name": "Custom Name"},
            )

        assert resp.status_code == 201
        data = resp.json()
        assert data["collection_id"] == cid
        assert data["name"] == "Custom Name"

    @patch("app.api.v1.files.minio_service")
    def test_upload_multiple_samples(self, mock_minio, client, all_sample_wavs):
        """Upload all sample WAVs to verify none cause errors."""
        mock_minio.upload_file.return_value = "audio/test.wav"

        # Create a collection for all files
        coll_resp = client.post("/api/v1/collections/", json={"name": "All Samples"})
        cid = coll_resp.json()["id"]

        uploaded = 0
        for wav_path in all_sample_wavs[:5]:  # Limit to 5 for speed
            with open(wav_path, "rb") as f:
                resp = client.post(
                    "/api/v1/files/",
                    files={"file": (wav_path.name, f, "audio/wav")},
                    data={"collection_id": cid},
                )
            assert resp.status_code == 201, f"Failed uploading {wav_path.name}: {resp.text}"
            uploaded += 1

        # Verify collection reflects the files
        coll = client.get(f"/api/v1/collections/{cid}")
        assert coll.json()["file_count"] == uploaded

    def test_upload_rejected_extension(self, client):
        """Upload a non-audio file should be rejected."""
        resp = client.post(
            "/api/v1/files/",
            files={"file": ("bad.txt", b"not audio", "text/plain")},
        )
        assert resp.status_code == 400

    @patch("app.api.v1.files.minio_service")
    def test_get_file(self, mock_minio, client, sample_wav):
        mock_minio.upload_file.return_value = f"audio/{sample_wav.name}"

        with open(sample_wav, "rb") as f:
            upload_resp = client.post(
                "/api/v1/files/",
                files={"file": (sample_wav.name, f, "audio/wav")},
            )
        fid = upload_resp.json()["id"]

        resp = client.get(f"/api/v1/files/{fid}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == fid
        # AudioFileWithAnalysis includes analysis arrays
        assert "speakers" in data
        assert "segments" in data
        assert "events" in data

    @patch("app.api.v1.files.minio_service")
    def test_update_file_metadata(self, mock_minio, client, sample_wav):
        mock_minio.upload_file.return_value = f"audio/{sample_wav.name}"

        with open(sample_wav, "rb") as f:
            upload_resp = client.post(
                "/api/v1/files/",
                files={"file": (sample_wav.name, f, "audio/wav")},
            )
        fid = upload_resp.json()["id"]

        resp = client.put(
            f"/api/v1/files/{fid}",
            json={"metadata": {"tagged": True}},
        )
        assert resp.status_code == 200
        assert resp.json()["metadata"] == {"tagged": True}

    @patch("app.api.v1.files.minio_service")
    def test_delete_file(self, mock_minio, client, sample_wav):
        mock_minio.upload_file.return_value = f"audio/{sample_wav.name}"
        mock_minio.delete_file.return_value = None

        with open(sample_wav, "rb") as f:
            upload_resp = client.post(
                "/api/v1/files/",
                files={"file": (sample_wav.name, f, "audio/wav")},
            )
        fid = upload_resp.json()["id"]

        resp = client.delete(f"/api/v1/files/{fid}")
        assert resp.status_code == 204

        resp = client.get(f"/api/v1/files/{fid}")
        assert resp.status_code == 404
