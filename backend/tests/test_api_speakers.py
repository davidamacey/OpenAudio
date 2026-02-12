"""
Tests for Speakers API endpoints.

Covers: list, get, update, delete, extract-embedding,
        match, merge, appearances.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.db.models import AudioFile, Speaker, SpeakerSegment


class TestListSpeakers:
    def test_list_empty(self, client):
        resp = client.get("/api/v1/speakers/")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_list_with_speakers(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        s1 = Speaker(name="Alice", file_id=af.id)
        s2 = Speaker(name="Bob", file_id=af.id)
        db.add_all([s1, s2])
        db.flush()

        resp = client.get("/api/v1/speakers/")
        assert resp.status_code == 200
        names = {s["name"] for s in resp.json()}
        assert "Alice" in names
        assert "Bob" in names

    def test_filter_by_file_id(self, client, db, create_audio_file):
        af1 = create_audio_file(name="a.wav")
        af2 = create_audio_file(name="b.wav")
        db.flush()
        s1 = Speaker(name="Alice", file_id=af1.id)
        s2 = Speaker(name="Bob", file_id=af2.id)
        db.add_all([s1, s2])
        db.flush()

        resp = client.get(f"/api/v1/speakers/?file_id={af1.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "Alice"

    def test_filter_by_collection_id(self, client, db, create_collection, create_audio_file):
        c = create_collection()
        af = create_audio_file(collection_id=c.id)
        db.flush()
        s = Speaker(name="Alice", file_id=af.id, collection_id=c.id)
        db.add(s)
        db.flush()

        resp = client.get(f"/api/v1/speakers/?collection_id={c.id}")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    def test_search_by_name(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        db.add_all([
            Speaker(name="Alice Wonderland", file_id=af.id),
            Speaker(name="Bob Builder", file_id=af.id),
        ])
        db.flush()

        resp = client.get("/api/v1/speakers/?search=alice")
        assert resp.status_code == 200
        assert len(resp.json()) == 1
        assert resp.json()[0]["name"] == "Alice Wonderland"

    def test_pagination(self, client, db, create_audio_file):
        af = create_audio_file()
        db.flush()
        for i in range(5):
            db.add(Speaker(name=f"Speaker {i}", file_id=af.id))
        db.flush()

        resp = client.get("/api/v1/speakers/?skip=2&limit=2")
        assert resp.status_code == 200
        assert len(resp.json()) == 2


class TestGetSpeaker:
    def test_get_speaker(self, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Alice", file_id=af.id, verified=True, speaker_metadata={"role": "host"})
        db.add(s)
        db.flush()

        resp = client.get(f"/api/v1/speakers/{s.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Alice"
        assert data["verified"] is True
        assert data["metadata"] == {"role": "host"}
        assert "segments" in data

    def test_get_speaker_with_segments(self, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Alice", file_id=af.id)
        db.add(s)
        db.flush()

        seg = SpeakerSegment(
            file_id=af.id, speaker_id=s.id, start_time=0.0, end_time=5.0
        )
        db.add(seg)
        db.flush()

        resp = client.get(f"/api/v1/speakers/{s.id}")
        assert resp.status_code == 200
        assert len(resp.json()["segments"]) == 1

    def test_get_speaker_exclude_segments(self, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Alice", file_id=af.id)
        db.add(s)
        db.flush()

        seg = SpeakerSegment(
            file_id=af.id, speaker_id=s.id, start_time=0.0, end_time=5.0
        )
        db.add(seg)
        db.flush()

        resp = client.get(f"/api/v1/speakers/{s.id}?include_segments=false")
        assert resp.status_code == 200
        assert resp.json()["segments"] == []

    def test_get_speaker_not_found(self, client):
        resp = client.get("/api/v1/speakers/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404


class TestUpdateSpeaker:
    def test_update_name(self, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Old Name", file_id=af.id)
        db.add(s)
        db.flush()

        resp = client.put(f"/api/v1/speakers/{s.id}", json={"name": "New Name"})
        assert resp.status_code == 200
        assert resp.json()["name"] == "New Name"

    def test_update_metadata(self, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Alice", file_id=af.id)
        db.add(s)
        db.flush()

        resp = client.put(
            f"/api/v1/speakers/{s.id}",
            json={"metadata": {"role": "guest", "color": "#ff0000"}},
        )
        assert resp.status_code == 200
        assert resp.json()["metadata"] == {"role": "guest", "color": "#ff0000"}

    def test_update_verified(self, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Alice", file_id=af.id, verified=False)
        db.add(s)
        db.flush()

        resp = client.put(f"/api/v1/speakers/{s.id}", json={"verified": True})
        assert resp.status_code == 200
        assert resp.json()["verified"] is True

    def test_update_not_found(self, client):
        resp = client.put(
            "/api/v1/speakers/00000000-0000-0000-0000-000000000000",
            json={"name": "X"},
        )
        assert resp.status_code == 404


class TestDeleteSpeaker:
    def test_delete_speaker(self, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Delete Me", file_id=af.id)
        db.add(s)
        db.flush()
        sid = s.id

        resp = client.delete(f"/api/v1/speakers/{sid}")
        assert resp.status_code == 204

        resp = client.get(f"/api/v1/speakers/{sid}")
        assert resp.status_code == 404

    def test_delete_not_found(self, client):
        resp = client.delete("/api/v1/speakers/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404


class TestExtractEmbedding:
    @patch("workers.gpu_tasks.extract_speaker_embedding")
    def test_extract_embedding(self, mock_celery, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Alice", file_id=af.id)
        db.add(s)
        db.flush()

        mock_celery.delay.return_value = MagicMock(id="celery-emb-1")

        resp = client.post(f"/api/v1/speakers/{s.id}/extract-embedding")
        assert resp.status_code == 202
        data = resp.json()
        assert data["speaker_id"] == str(s.id)
        assert data["status"] == "pending"
        assert "task_id" in data

    def test_extract_embedding_not_found(self, client):
        resp = client.post(
            "/api/v1/speakers/00000000-0000-0000-0000-000000000000/extract-embedding"
        )
        assert resp.status_code == 404


class TestFindMatchingSpeakers:
    @patch("app.services.opensearch_service.find_matching_speaker")
    @patch("app.services.opensearch_service.get_speaker_embedding")
    def test_match_with_results(self, mock_get_emb, mock_find, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Alice", file_id=af.id)
        db.add(s)
        db.flush()

        mock_get_emb.return_value = [0.1] * 256
        mock_find.return_value = {
            "speaker_uuid": str(s.id),
            "name": "Alice Copy",
            "confidence": 0.92,
            "media_file_id": str(af.id),
        }

        resp = client.post(f"/api/v1/speakers/match?speaker_id={s.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1
        assert data[0]["similarity"] == 0.92

    @patch("app.services.opensearch_service.get_speaker_embedding")
    def test_match_no_embedding(self, mock_get_emb, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Alice", file_id=af.id)
        db.add(s)
        db.flush()

        mock_get_emb.return_value = None

        resp = client.post(f"/api/v1/speakers/match?speaker_id={s.id}")
        assert resp.status_code == 400

    def test_match_speaker_not_found(self, client):
        resp = client.post(
            "/api/v1/speakers/match?speaker_id=00000000-0000-0000-0000-000000000000"
        )
        assert resp.status_code == 404


class TestMergeSpeakers:
    @patch("app.services.opensearch_service.merge_speaker_embeddings")
    def test_merge_success(self, mock_merge, client, db, create_audio_file):
        af = create_audio_file()
        s1 = Speaker(name="Source", file_id=af.id)
        s2 = Speaker(name="Target", file_id=af.id)
        db.add_all([s1, s2])
        db.flush()

        seg = SpeakerSegment(
            file_id=af.id, speaker_id=s1.id, start_time=0.0, end_time=1.0
        )
        db.add(seg)
        db.flush()

        resp = client.post(
            f"/api/v1/speakers/merge?source_speaker_id={s1.id}&target_speaker_id={s2.id}"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["target_speaker_id"] == str(s2.id)
        assert data["merged_from"] == str(s1.id)
        mock_merge.assert_called_once()

    @patch("app.services.opensearch_service.merge_speaker_embeddings")
    def test_merge_source_not_found(self, mock_merge, client, db, create_audio_file):
        af = create_audio_file()
        s2 = Speaker(name="Target", file_id=af.id)
        db.add(s2)
        db.flush()

        resp = client.post(
            f"/api/v1/speakers/merge?source_speaker_id=00000000-0000-0000-0000-000000000000&target_speaker_id={s2.id}"
        )
        assert resp.status_code == 404

    @patch("app.services.opensearch_service.merge_speaker_embeddings")
    def test_merge_target_not_found(self, mock_merge, client, db, create_audio_file):
        af = create_audio_file()
        s1 = Speaker(name="Source", file_id=af.id)
        db.add(s1)
        db.flush()

        resp = client.post(
            f"/api/v1/speakers/merge?source_speaker_id={s1.id}&target_speaker_id=00000000-0000-0000-0000-000000000000"
        )
        assert resp.status_code == 404


class TestSpeakerAppearances:
    def test_appearances_no_segments(self, client, db, create_audio_file):
        af = create_audio_file()
        s = Speaker(name="Alice", file_id=af.id)
        db.add(s)
        db.flush()

        resp = client.get(f"/api/v1/speakers/{s.id}/appearances")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_files"] == 0
        assert data["appearances"] == []

    def test_appearances_with_segments(self, client, db, create_audio_file):
        af1 = create_audio_file(name="file1.wav")
        af2 = create_audio_file(name="file2.wav")
        s = Speaker(name="Alice", file_id=af1.id)
        db.add(s)
        db.flush()

        db.add_all([
            SpeakerSegment(file_id=af1.id, speaker_id=s.id, start_time=0.0, end_time=5.0),
            SpeakerSegment(file_id=af1.id, speaker_id=s.id, start_time=10.0, end_time=15.0),
            SpeakerSegment(file_id=af2.id, speaker_id=s.id, start_time=0.0, end_time=3.0),
        ])
        db.flush()

        resp = client.get(f"/api/v1/speakers/{s.id}/appearances")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_files"] == 2
        assert data["speaker_name"] == "Alice"

    def test_appearances_not_found(self, client):
        resp = client.get(
            "/api/v1/speakers/00000000-0000-0000-0000-000000000000/appearances"
        )
        assert resp.status_code == 404
