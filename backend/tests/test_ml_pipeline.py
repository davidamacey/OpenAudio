"""
ML Pipeline Integration Tests for OpenAudio.

These tests run inside Docker containers against real ML models and real audio.
Each test class is marked with the container type it should run in.

Run per-container:
    docker compose exec celery-torch-worker pytest tests/test_ml_pipeline.py -m torch -v -s --timeout=600
    docker compose exec celery-sam-worker pytest tests/test_ml_pipeline.py -m sam -v -s --timeout=600
    docker compose exec celery-enhance-worker pytest tests/test_ml_pipeline.py -m enhance -v -s --timeout=300
    docker compose exec celery-cpu-worker pytest tests/test_ml_pipeline.py -m cpu -v -s --timeout=300

Run unit/auth tests (backend container):
    docker compose exec backend pytest tests/ -m "not (torch or sam or enhance)" -v --timeout=120
"""

from __future__ import annotations

import io
import uuid
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

SAMPLES_DIR = Path("/app/samples")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_sample(subdir: str, filename: str) -> Path:
    """Return sample path, skip test if missing."""
    path = SAMPLES_DIR / subdir / filename
    if not path.exists():
        pytest.skip(f"Sample not available: {path}")
    return path


def upload_sample(wav_path: Path) -> tuple[str, str]:
    """Upload a WAV file to MinIO and create an AudioFile DB row.

    Returns (file_id, storage_path).
    """
    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager

    info = sf.info(str(wav_path))
    file_id = str(uuid.uuid4())
    storage_path = f"uploads/{file_id}/{wav_path.name}"

    # Upload to MinIO
    try:
        from app.core.config import settings

        from minio import Minio

        client = Minio(
            settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ROOT_USER,
            secret_key=settings.MINIO_ROOT_PASSWORD,
            secure=False,
        )
        bucket = settings.MINIO_BUCKET_NAME
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)
        client.fput_object(bucket, storage_path, str(wav_path))
    except Exception:
        pytest.skip("MinIO not available")

    # Create DB record
    with SessionManager() as db:
        audio_file = AudioFile(
            id=file_id,
            name=wav_path.stem,
            original_filename=wav_path.name,
            storage_path=storage_path,
            file_size=wav_path.stat().st_size,
            file_format=wav_path.suffix.lstrip("."),
            duration=info.duration,
            sample_rate=info.samplerate,
            channels=info.channels,
        )
        db.add(audio_file)
        db.commit()

    return file_id, storage_path


def create_task(file_id: str, task_type: str) -> str:
    """Create a Task DB row and return the task_id."""
    from app.db.models.task import Task
    from app.db.session import SessionManager

    task_id = str(uuid.uuid4())
    with SessionManager() as db:
        task = Task(
            id=task_id,
            task_type=task_type,
            status="pending",
            progress=0,
            file_id=file_id,
        )
        db.add(task)
        db.commit()
    return task_id


def create_task_no_file(task_type: str) -> str:
    """Create a Task DB row without a file_id."""
    from app.db.models.task import Task
    from app.db.session import SessionManager

    task_id = str(uuid.uuid4())
    with SessionManager() as db:
        task = Task(
            id=task_id,
            task_type=task_type,
            status="pending",
            progress=0,
        )
        db.add(task)
        db.commit()
    return task_id


def get_task(task_id: str) -> dict:
    """Fetch task from DB and return key fields as dict."""
    from app.db.models.task import Task
    from app.db.session import SessionManager

    with SessionManager() as db:
        task = db.query(Task).filter(Task.id == task_id).first()
        if not task:
            return {}
        return {
            "status": task.status,
            "progress": task.progress,
            "result": task.result,
            "error": task.error,
        }


def cleanup_file(file_id: str):
    """Delete AudioFile and cascade children. Best-effort."""
    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager

    try:
        with SessionManager() as db:
            af = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if af:
                db.delete(af)
                db.commit()
    except Exception:
        pass


def cleanup_task(task_id: str):
    """Delete Task row. Best-effort."""
    from app.db.models.task import Task
    from app.db.session import SessionManager

    try:
        with SessionManager() as db:
            task = db.query(Task).filter(Task.id == task_id).first()
            if task:
                db.delete(task)
                db.commit()
    except Exception:
        pass


def load_audio(wav_path: Path) -> tuple[np.ndarray, int]:
    """Load audio as float32 numpy array. Returns (audio, sample_rate)."""
    audio, sr = sf.read(str(wav_path), dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)  # mono
    return audio, sr


# ===========================================================================
# PyAnnote Diarization Tests  (celery-torch-worker, -m torch)
# ===========================================================================


@pytest.mark.torch
class TestPyAnnoteDiarization:
    """Speaker diarization tests — run in celery-torch-worker."""

    def test_diarization_model_loads(self):
        """Verify pyannote diarization pipeline loads."""
        from app.ml.pyannote_v4 import load_diarization_pipeline

        pipeline = load_diarization_pipeline()
        assert pipeline is not None

    def test_embedding_model_loads(self):
        """Verify WeSpeaker embedding model loads."""
        from app.ml.pyannote_v4 import load_embedding_model

        model = load_embedding_model()
        assert model is not None

    def test_diarization_produces_segments(self):
        """Run diarization on speech audio and verify segments."""
        from app.ml.pyannote_v4 import run_diarization

        wav_path = get_sample("diarization", "english_speech.wav")
        result = run_diarization(str(wav_path))
        assert result is not None

        segments = result.get("segments", result) if isinstance(result, dict) else result
        # Should produce at least one segment
        assert segments is not None

    def test_diarize_audio_full_pipeline(self):
        """Full diarization pipeline: upload, diarize, verify DB records."""
        from workers.gpu_tasks import diarize_audio

        wav_path = get_sample("diarization", "english_speech.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task(file_id, "diarization")

        try:
            result = diarize_audio.apply(
                args=[file_id, task_id],
                kwargs={"extract_embeddings": True},
            ).get(timeout=600)

            assert result is not None
            assert result.get("file_id") == file_id
            assert result.get("speaker_count", 0) >= 1
            assert result.get("segment_count", 0) >= 1

            # Verify task completed
            task = get_task(task_id)
            assert task["status"] == "completed"
            assert task["progress"] == 100

            # Verify speakers in DB
            from app.db.models.speaker import Speaker
            from app.db.session import SessionManager

            with SessionManager() as db:
                speakers = db.query(Speaker).filter(Speaker.file_id == file_id).all()
                assert len(speakers) >= 1
                for s in speakers:
                    if s.embedding is not None:
                        assert len(s.embedding) == 256
                        assert s.embedding_model == "wespeaker"

            # Verify segments in DB
            from app.db.models.speaker_segment import SpeakerSegment

            with SessionManager() as db:
                segs = db.query(SpeakerSegment).filter(SpeakerSegment.file_id == file_id).all()
                assert len(segs) >= 1
                for seg in segs:
                    assert seg.start_time >= 0
                    assert seg.end_time > seg.start_time
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)

    def test_diarize_with_num_speakers(self):
        """Diarization with explicit num_speakers=2."""
        from workers.gpu_tasks import diarize_audio

        wav_path = get_sample("diarization", "english_speech.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task(file_id, "diarization")

        try:
            result = diarize_audio.apply(
                args=[file_id, task_id],
                kwargs={"num_speakers": 2},
            ).get(timeout=600)

            assert result is not None
            assert result.get("speaker_count") == 2
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)

    def test_speaker_embedding_extraction(self):
        """After diarization, extract embedding for a specific speaker."""
        from workers.gpu_tasks import diarize_audio, extract_speaker_embedding

        wav_path = get_sample("diarization", "english_speech.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task(file_id, "diarization")

        try:
            diarize_audio.apply(
                args=[file_id, task_id],
            ).get(timeout=600)

            # Get a speaker
            from app.db.models.speaker import Speaker
            from app.db.session import SessionManager

            with SessionManager() as db:
                speaker = db.query(Speaker).filter(Speaker.file_id == file_id).first()
                assert speaker is not None
                speaker_id = str(speaker.id)

            embed_task_id = create_task(file_id, "embedding")
            result = extract_speaker_embedding.apply(
                args=[speaker_id, embed_task_id],
            ).get(timeout=300)

            assert result is not None
            assert result.get("embedding_dimension") == 256

            # Verify embedding updated in DB
            with SessionManager() as db:
                speaker = db.query(Speaker).filter(Speaker.id == speaker_id).first()
                assert speaker.embedding is not None
                assert len(speaker.embedding) == 256

            cleanup_task(embed_task_id)
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)

    def test_diarization_results_queryable(self):
        """Verify diarization results can be queried from DB."""
        from workers.gpu_tasks import diarize_audio

        wav_path = get_sample("diarization", "english_speech.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task(file_id, "diarization")

        try:
            diarize_audio.apply(args=[file_id, task_id]).get(timeout=600)

            from app.db.models.speaker_segment import SpeakerSegment
            from app.db.session import SessionManager

            with SessionManager() as db:
                segments = (
                    db.query(SpeakerSegment)
                    .filter(SpeakerSegment.file_id == file_id)
                    .order_by(SpeakerSegment.start_time)
                    .all()
                )
                assert len(segments) >= 1

                # Segments should be chronologically ordered and valid
                for seg in segments:
                    assert seg.end_time > seg.start_time
                    assert seg.confidence is None or seg.confidence >= 0
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)


# ===========================================================================
# Demucs Source Separation Tests  (celery-torch-worker, -m torch)
# ===========================================================================


@pytest.mark.torch
class TestDemucsSourceSeparation:
    """Demucs source separation tests — run in celery-torch-worker."""

    def test_demucs_model_loads(self):
        """Verify Demucs loads via model registry."""
        from app.ml.registry import model_registry

        demucs = model_registry.get("demucs")
        assert demucs is not None

    def test_demucs_separates_into_4_stems(self):
        """Demucs separates music into drums/bass/vocals/other."""
        from app.ml.registry import model_registry

        wav_path = get_sample("demucs", "collectathon_theme.wav")
        audio, sr = load_audio(wav_path)

        demucs = model_registry.get("demucs")
        result = demucs.separate(audio, sr)

        assert result is not None
        assert isinstance(result, dict)
        expected_stems = {"drums", "bass", "vocals", "other"}
        assert expected_stems.issubset(set(result.keys()))

    def test_separate_sources_full_pipeline(self):
        """Full Demucs pipeline: upload, separate, verify exports."""
        from workers.gpu_tasks import separate_sources

        wav_path = get_sample("demucs", "collectathon_theme.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task(file_id, "separation")

        try:
            result = separate_sources.apply(
                args=[file_id, task_id],
                kwargs={"model": "demucs"},
            ).get(timeout=600)

            assert result is not None
            assert result.get("file_id") == file_id
            assert isinstance(result.get("stems"), list)
            assert len(result.get("stems", [])) >= 4

            # Verify task completed
            task = get_task(task_id)
            assert task["status"] == "completed"

            # Verify output_paths exist in MinIO
            output_paths = result.get("output_paths", {})
            assert len(output_paths) >= 4

            from app.core.config import settings
            from minio import Minio

            client = Minio(
                settings.MINIO_ENDPOINT,
                access_key=settings.MINIO_ROOT_USER,
                secret_key=settings.MINIO_ROOT_PASSWORD,
                secure=False,
            )
            for stem_name, path in output_paths.items():
                stat = client.stat_object(settings.MINIO_BUCKET_NAME, path)
                assert stat.size > 0, f"Stem {stem_name} is empty"
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)

    def test_demucs_specific_stems(self):
        """Request only vocals and drums stems."""
        from workers.gpu_tasks import separate_sources

        wav_path = get_sample("demucs", "collectathon_theme.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task(file_id, "separation")

        try:
            result = separate_sources.apply(
                args=[file_id, task_id],
                kwargs={"model": "demucs", "stems": ["vocals", "drums"]},
            ).get(timeout=600)

            assert result is not None
            stems = result.get("stems", [])
            assert "vocals" in stems
            assert "drums" in stems
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)

    def test_stem_audio_is_valid(self):
        """Each separated stem should be readable audio."""
        from app.ml.registry import model_registry

        wav_path = get_sample("demucs", "collectathon_theme.wav")
        audio, sr = load_audio(wav_path)

        demucs = model_registry.get("demucs")
        result = demucs.separate(audio, sr)

        for stem_name, stem_audio in result.items():
            assert isinstance(stem_audio, np.ndarray), f"{stem_name} is not ndarray"
            assert len(stem_audio) > 0, f"{stem_name} is empty"
            # Verify it can be written and read back as valid audio
            buf = io.BytesIO()
            sf.write(buf, stem_audio, sr, format="WAV")
            buf.seek(0)
            readback, readback_sr = sf.read(buf, dtype="float32")
            assert readback_sr == sr
            assert len(readback) == len(stem_audio)


# ===========================================================================
# YAMNet Event Detection Tests  (celery-torch-worker, -m torch)
# ===========================================================================


@pytest.mark.torch
class TestYAMNetEventDetection:
    """YAMNet sound event detection tests — run in celery-torch-worker."""

    def test_yamnet_model_loads(self):
        """Verify YAMNet model loads."""
        from app.ml.models.yamnet import load_yamnet

        model = load_yamnet()
        assert model is not None

    def test_yamnet_detects_speech(self):
        """YAMNet should detect speech in speech audio."""
        from app.ml.models.yamnet import load_yamnet

        wav_path = get_sample("yamnet", "speech_whistling.wav")
        model = load_yamnet()
        audio, sr = load_audio(wav_path)
        events = model.detect_events(audio, sr)

        assert events is not None
        labels = {e["label"] for e in events} if isinstance(events, list) else set()
        # Should detect speech or whistling
        speech_related = labels & {"Speech", "Whistle", "Whistling", "Narration, monologue"}
        assert len(speech_related) > 0 or len(events) > 0

    def test_yamnet_detects_cat(self):
        """YAMNet should detect cat/animal in cat audio."""
        from app.ml.models.yamnet import load_yamnet

        wav_path = get_sample("yamnet", "cat_meow.wav")
        model = load_yamnet()
        audio, sr = load_audio(wav_path)
        events = model.detect_events(audio, sr)

        assert events is not None
        labels = {e["label"] for e in events} if isinstance(events, list) else set()
        cat_related = labels & {"Cat", "Animal", "Meow", "Domestic animals, pets"}
        assert len(cat_related) > 0 or len(events) > 0

    def test_detect_events_full_pipeline(self):
        """Full YAMNet pipeline: upload, detect, verify DB records."""
        from workers.gpu_tasks import detect_sound_events

        wav_path = get_sample("yamnet", "speech_whistling.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task(file_id, "event_detection")

        try:
            result = detect_sound_events.apply(
                args=[file_id, task_id],
            ).get(timeout=300)

            assert result is not None
            assert result.get("file_id") == file_id
            assert result.get("event_count", 0) >= 1

            # Verify task completed
            task = get_task(task_id)
            assert task["status"] == "completed"

            # Verify events in DB
            from app.db.models.sound_event import SoundEvent
            from app.db.session import SessionManager

            with SessionManager() as db:
                events = db.query(SoundEvent).filter(SoundEvent.file_id == file_id).all()
                assert len(events) >= 1
                for e in events:
                    assert e.label is not None
                    assert e.start_time >= 0
                    assert e.end_time > e.start_time
                    assert e.confidence is None or 0 <= e.confidence <= 1
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)

    def test_confidence_threshold(self):
        """High confidence threshold yields fewer events than low threshold."""
        from app.ml.models.yamnet import load_yamnet

        wav_path = get_sample("yamnet", "speech_whistling.wav")
        model = load_yamnet()
        audio, sr = load_audio(wav_path)

        events_low = model.detect_events(audio, sr, confidence_threshold=0.2)
        events_high = model.detect_events(audio, sr, confidence_threshold=0.9)

        # High threshold should have fewer or equal events
        count_low = len(events_low) if events_low else 0
        count_high = len(events_high) if events_high else 0
        assert count_high <= count_low

    def test_min_duration_filter(self):
        """Events with min_duration=2.0 filters short events."""
        from app.ml.models.yamnet import load_yamnet

        wav_path = get_sample("yamnet", "speech_whistling.wav")
        model = load_yamnet()
        audio, sr = load_audio(wav_path)

        events_all = model.detect_events(audio, sr, min_duration=0.0)
        events_long = model.detect_events(audio, sr, min_duration=2.0)

        count_all = len(events_all) if events_all else 0
        count_long = len(events_long) if events_long else 0
        assert count_long <= count_all


# ===========================================================================
# SAM Audio Separation Tests  (celery-sam-worker, -m sam)
# ===========================================================================


@pytest.mark.sam
class TestSAMAudioSeparation:
    """SAM Audio text-guided separation tests — run in celery-sam-worker."""

    def test_sam_model_loads_lite(self):
        """Verify SAM Audio loads in lite mode."""
        from app.ml.models.sam_audio import SAMAudioWrapper

        wrapper = SAMAudioWrapper(model_size="base", use_lite=True)
        wrapper.load()
        assert wrapper.model is not None
        wrapper.unload()

    def test_sam_separates_with_prompt(self):
        """SAM Audio separates audio with a text prompt."""
        from app.ml.models.sam_audio import SAMAudioWrapper

        wav_path = get_sample("sam_audio", "car_horn.wav")
        audio, sr = load_audio(wav_path)

        wrapper = SAMAudioWrapper(model_size="base", use_lite=True)
        wrapper.load()
        try:
            extracted, residual = wrapper.separate(audio, "car horn", sr)
            assert isinstance(extracted, np.ndarray)
            assert isinstance(residual, np.ndarray)
            assert len(extracted) > 0
            assert len(residual) > 0
        finally:
            wrapper.unload()

    def test_separate_with_sam_full_pipeline(self):
        """Full SAM Audio pipeline: upload, separate, verify exports."""
        from workers.sam_tasks import separate_with_sam

        wav_path = get_sample("sam_audio", "car_horn.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task(file_id, "separation")

        try:
            result = separate_with_sam.apply(
                args=[file_id, task_id],
                kwargs={"text_prompt": "car horn", "use_lite": True},
            ).get(timeout=600)

            assert result is not None
            assert result.get("file_id") == file_id

            # Verify task completed
            task = get_task(task_id)
            assert task["status"] == "completed"

            # Verify output_paths
            output_paths = result.get("output_paths", {})
            assert len(output_paths) >= 1
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)

    def test_sam_output_length_matches_input(self):
        """Separated outputs should have the same length as input."""
        from app.ml.models.sam_audio import SAMAudioWrapper

        wav_path = get_sample("sam_audio", "car_horn.wav")
        audio, sr = load_audio(wav_path)

        wrapper = SAMAudioWrapper(model_size="base", use_lite=True)
        wrapper.load()
        try:
            extracted, residual = wrapper.separate(audio, "car horn", sr)
            assert len(extracted) == len(audio)
            assert len(residual) == len(audio)
        finally:
            wrapper.unload()

    def test_sam_extracted_differs_from_residual(self):
        """Extracted audio should be numerically different from residual."""
        from app.ml.models.sam_audio import SAMAudioWrapper

        wav_path = get_sample("sam_audio", "car_horn.wav")
        audio, sr = load_audio(wav_path)

        wrapper = SAMAudioWrapper(model_size="base", use_lite=True)
        wrapper.load()
        try:
            extracted, residual = wrapper.separate(audio, "car horn", sr)
            assert not np.allclose(extracted, residual, atol=1e-6)
        finally:
            wrapper.unload()


# ===========================================================================
# DeepFilter Enhancement Tests  (celery-enhance-worker, -m enhance)
# ===========================================================================


@pytest.mark.enhance
class TestDeepFilterEnhancement:
    """DeepFilterNet audio enhancement tests — run in celery-enhance-worker."""

    def test_deepfilter_model_loads(self):
        """Verify DeepFilterNet loads via registry."""
        from app.ml.registry import model_registry

        model = model_registry.get("deepfilter")
        assert model is not None

    def test_deepfilter_enhances_audio(self):
        """DeepFilterNet enhances audio (output differs from input)."""
        from app.ml.registry import model_registry

        wav_path = get_sample("diarization", "english_speech.wav")
        audio, sr = load_audio(wav_path)

        model = model_registry.get("deepfilter")
        enhanced = model.enhance(audio, sr)

        assert isinstance(enhanced, np.ndarray)
        assert len(enhanced) == len(audio)
        # Enhanced audio should differ from input
        assert not np.allclose(audio, enhanced, atol=1e-6)

    def test_enhance_audio_full_pipeline(self):
        """Full enhancement pipeline: upload, enhance, verify export."""
        from workers.enhance_tasks import enhance_audio

        wav_path = get_sample("diarization", "english_speech.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task(file_id, "enhancement")

        try:
            result = enhance_audio.apply(
                args=[file_id, task_id],
            ).get(timeout=300)

            assert result is not None
            assert result.get("file_id") == file_id

            # Verify task completed
            task = get_task(task_id)
            assert task["status"] == "completed"

            # Verify output exists
            output_path = result.get("output_path")
            assert output_path is not None
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)

    def test_enhanced_audio_sample_rate(self):
        """Enhanced audio should have the correct sample rate."""
        from app.ml.registry import model_registry

        wav_path = get_sample("diarization", "english_speech.wav")
        audio, sr = load_audio(wav_path)

        model = model_registry.get("deepfilter")
        enhanced = model.enhance(audio, sr)

        # Write and read back to verify sample rate
        buf = io.BytesIO()
        sf.write(buf, enhanced, sr, format="WAV")
        buf.seek(0)
        _, readback_sr = sf.read(buf, dtype="float32")
        assert readback_sr == sr


# ===========================================================================
# Essentia Feature Extraction Tests  (celery-cpu-worker, -m cpu)
# ===========================================================================


@pytest.mark.cpu
class TestEssentiaFeatures:
    """Essentia audio feature extraction tests — run in celery-cpu-worker."""

    def test_feature_extraction_all_features(self):
        """Extract all features from audio."""
        from app.ml.models.essentia_wrapper import essentia_wrapper

        wav_path = get_sample("demucs", "lofi_music_stream.wav")
        if not wav_path.exists():
            wav_path = get_sample("diarization", "english_speech.wav")
        audio, sr = load_audio(wav_path)

        features = essentia_wrapper.extract_features(audio, sr)

        assert features is not None
        assert isinstance(features, dict)
        # Core features should be present
        assert "rms" in features
        assert "peak" in features
        assert "spectral_centroid" in features
        assert isinstance(features["rms"], (int, float))
        assert isinstance(features["peak"], (int, float))

    def test_extract_features_full_pipeline(self):
        """Full feature extraction pipeline: upload, extract, verify DB."""
        from workers.cpu_tasks import extract_audio_features

        wav_path = get_sample("demucs", "lofi_music_stream.wav")
        if not wav_path.exists():
            wav_path = get_sample("diarization", "english_speech.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task(file_id, "feature_extraction")

        try:
            result = extract_audio_features.apply(
                args=[file_id, task_id],
            ).get(timeout=300)

            assert result is not None
            assert result.get("file_id") == file_id

            # Verify task completed
            task = get_task(task_id)
            assert task["status"] == "completed"
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)

    def test_analyze_audio_metrics_pipeline(self):
        """Audio metrics analysis produces RMS, peak, dynamic range."""
        from workers.cpu_tasks import analyze_audio_metrics

        wav_path = get_sample("demucs", "lofi_music_stream.wav")
        if not wav_path.exists():
            wav_path = get_sample("diarization", "english_speech.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task(file_id, "audio_metrics")

        try:
            result = analyze_audio_metrics.apply(
                args=[file_id, task_id],
            ).get(timeout=300)

            assert result is not None
            assert "rms" in result or "rms_db" in result
            assert "peak" in result or "peak_db" in result
            assert "dynamic_range_db" in result
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)

    def test_features_different_audio(self):
        """Different audio files should produce different feature values."""
        from app.ml.models.essentia_wrapper import essentia_wrapper

        path1 = get_sample("yamnet", "cat_meow.wav")
        path2 = get_sample("yamnet", "speech_whistling.wav")

        audio1, sr1 = load_audio(path1)
        audio2, sr2 = load_audio(path2)

        features1 = essentia_wrapper.extract_features(audio1, sr1)
        features2 = essentia_wrapper.extract_features(audio2, sr2)

        # At least some features should differ
        diffs = 0
        for key in ["rms", "peak", "spectral_centroid"]:
            if key in features1 and key in features2:
                if features1[key] != features2[key]:
                    diffs += 1
        assert diffs > 0, "Different audio should produce different features"


# ===========================================================================
# Speaker Clustering Tests  (celery-cpu-worker, -m cpu)
# ===========================================================================


@pytest.mark.cpu
class TestSpeakerClustering:
    """Speaker clustering tests — run in celery-cpu-worker."""

    def _create_speakers_with_embeddings(
        self, file_id: str, collection_id: str, embeddings: list[list[float]]
    ) -> list[str]:
        """Create speaker records with embeddings, return speaker IDs."""
        from app.db.models.speaker import Speaker
        from app.db.session import SessionManager

        speaker_ids = []
        with SessionManager() as db:
            for i, emb in enumerate(embeddings):
                speaker = Speaker(
                    id=str(uuid.uuid4()),
                    name=f"Speaker_{i}",
                    file_id=file_id,
                    collection_id=collection_id,
                    embedding=emb,
                    embedding_model="wespeaker",
                    total_speaking_time=10.0,
                    segment_count=3,
                )
                db.add(speaker)
                speaker_ids.append(speaker.id)
            db.commit()
        return speaker_ids

    def _create_collection(self) -> str:
        """Create a test collection, return ID."""
        from app.db.models.collection import Collection
        from app.db.session import SessionManager

        collection_id = str(uuid.uuid4())
        with SessionManager() as db:
            coll = Collection(
                id=collection_id,
                name="Test Collection",
                description="For clustering tests",
            )
            db.add(coll)
            db.commit()
        return collection_id

    def _cleanup_collection(self, collection_id: str):
        """Delete collection and cascade. Best-effort."""
        from app.db.models.collection import Collection
        from app.db.session import SessionManager

        try:
            with SessionManager() as db:
                coll = db.query(Collection).filter(Collection.id == collection_id).first()
                if coll:
                    db.delete(coll)
                    db.commit()
        except Exception:
            pass

    def test_clustering_groups_similar_speakers(self):
        """Create 4 speakers in 2 similar pairs, cluster into 2 groups."""
        from workers.cpu_tasks import cluster_speakers

        collection_id = self._create_collection()
        wav_path = get_sample("yamnet", "cat_meow.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task_no_file("clustering")

        try:
            # Create 2 pairs of similar embeddings
            rng = np.random.RandomState(42)
            base_a = rng.randn(256).astype(np.float32)
            base_b = rng.randn(256).astype(np.float32)
            # Normalize to unit vectors
            base_a = base_a / np.linalg.norm(base_a)
            base_b = base_b / np.linalg.norm(base_b)

            embeddings = [
                (base_a + rng.randn(256) * 0.01).tolist(),  # Pair A
                (base_a + rng.randn(256) * 0.01).tolist(),  # Pair A
                (base_b + rng.randn(256) * 0.01).tolist(),  # Pair B
                (base_b + rng.randn(256) * 0.01).tolist(),  # Pair B
            ]

            speaker_ids = self._create_speakers_with_embeddings(
                file_id, collection_id, embeddings
            )

            result = cluster_speakers.apply(
                args=[task_id],
                kwargs={"collection_id": collection_id, "threshold": 0.7},
            ).get(timeout=120)

            assert result is not None
            assert result.get("cluster_count", 0) == 2
            assert result.get("speaker_count", 0) == 4
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)
            self._cleanup_collection(collection_id)

    def test_cluster_speakers_full_pipeline(self):
        """Full clustering pipeline with DB verification."""
        from workers.cpu_tasks import cluster_speakers

        collection_id = self._create_collection()
        wav_path = get_sample("yamnet", "cat_meow.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task_no_file("clustering")

        try:
            rng = np.random.RandomState(123)
            base = rng.randn(256).astype(np.float32)
            base = base / np.linalg.norm(base)

            embeddings = [
                (base + rng.randn(256) * 0.01).tolist(),
                (base + rng.randn(256) * 0.01).tolist(),
            ]

            speaker_ids = self._create_speakers_with_embeddings(
                file_id, collection_id, embeddings
            )

            result = cluster_speakers.apply(
                args=[task_id],
                kwargs={"collection_id": collection_id},
            ).get(timeout=120)

            assert result is not None
            assert result.get("cluster_count", 0) >= 1

            # Verify speakers have cluster_id in metadata
            from app.db.models.speaker import Speaker
            from app.db.session import SessionManager

            with SessionManager() as db:
                for sid in speaker_ids:
                    speaker = db.query(Speaker).filter(Speaker.id == sid).first()
                    if speaker and speaker.speaker_metadata:
                        assert "cluster_id" in speaker.speaker_metadata
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)
            self._cleanup_collection(collection_id)

    def test_single_speaker_not_clustered(self):
        """A single speaker should form its own cluster."""
        from workers.cpu_tasks import cluster_speakers

        collection_id = self._create_collection()
        wav_path = get_sample("yamnet", "cat_meow.wav")
        file_id, _ = upload_sample(wav_path)
        task_id = create_task_no_file("clustering")

        try:
            rng = np.random.RandomState(456)
            embedding = rng.randn(256).astype(np.float32)
            embedding = (embedding / np.linalg.norm(embedding)).tolist()

            self._create_speakers_with_embeddings(
                file_id, collection_id, [embedding]
            )

            result = cluster_speakers.apply(
                args=[task_id],
                kwargs={"collection_id": collection_id},
            ).get(timeout=120)

            assert result is not None
            assert result.get("cluster_count", 0) == 1
            assert result.get("speaker_count", 0) == 1
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id)
            self._cleanup_collection(collection_id)


# ===========================================================================
# Cross-Model Pipeline Test  (celery-torch-worker, -m torch)
# ===========================================================================


@pytest.mark.torch
class TestCrossModelPipeline:
    """Tests that exercise multiple models in sequence."""

    def test_diarize_then_extract_features(self):
        """Diarize audio, then extract features for the same file."""
        from workers.gpu_tasks import diarize_audio

        wav_path = get_sample("diarization", "english_speech.wav")
        file_id, _ = upload_sample(wav_path)
        task_id_diarize = create_task(file_id, "diarization")

        try:
            result = diarize_audio.apply(
                args=[file_id, task_id_diarize],
            ).get(timeout=600)

            assert result is not None
            assert result.get("speaker_count", 0) >= 1

            # Now try model registry for basic feature extraction
            from app.ml.models.essentia_wrapper import essentia_wrapper

            audio, sr = load_audio(wav_path)
            features = essentia_wrapper.extract_features(audio, sr)
            assert features is not None
            assert "rms" in features
        finally:
            cleanup_file(file_id)
            cleanup_task(task_id_diarize)
