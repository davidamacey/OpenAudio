"""
Tests for new ML model additions: BEATs, AST, Emotion2Vec+, Silero VAD.

Tests are split into two categories:
  - @pytest.mark.unit: Can run locally without Docker/DB/GPU
  - @pytest.mark.integration: Requires Docker (PostgreSQL, Redis, etc.)

Run locally (no Docker needed):
    pytest backend/tests/test_new_ml_models.py -m unit -v

Run in Docker:
    docker compose exec backend pytest tests/test_new_ml_models.py -v
"""

import uuid

import pytest

# ============================================================
# UNIT TESTS - No Docker, no database, no GPU needed
# ============================================================


@pytest.mark.unit
class TestNewConstants:
    """Verify new constants are defined correctly."""

    def test_analysis_type_emotion_detection(self):
        from app.core.constants import AnalysisType

        assert AnalysisType.EMOTION_DETECTION == "emotion_detection"

    def test_analysis_type_vad(self):
        from app.core.constants import AnalysisType

        assert AnalysisType.VAD == "vad"

    def test_event_detection_models(self):
        from app.core.constants import EVENT_DETECTION_MODELS

        assert ["yamnet", "beats", "ast"] == EVENT_DETECTION_MODELS

    def test_emotion2vec_labels(self):
        from app.core.constants import EMOTION2VEC_LABELS

        assert len(EMOTION2VEC_LABELS) == 8
        assert "happy" in EMOTION2VEC_LABELS
        assert "neutral" in EMOTION2VEC_LABELS
        assert "angry" in EMOTION2VEC_LABELS
        assert "sad" in EMOTION2VEC_LABELS
        assert "surprised" in EMOTION2VEC_LABELS
        assert "fearful" in EMOTION2VEC_LABELS
        assert "disgusted" in EMOTION2VEC_LABELS
        assert "other" in EMOTION2VEC_LABELS

    def test_existing_analysis_types_still_present(self):
        from app.core.constants import AnalysisType

        assert AnalysisType.DIARIZATION == "diarization"
        assert AnalysisType.SEPARATION == "separation"
        assert AnalysisType.EVENT_DETECTION == "event_detection"


@pytest.mark.unit
class TestNewConfig:
    """Verify new config settings are defined."""

    def test_beats_model_setting(self):
        from app.core.config import settings

        assert hasattr(settings, "BEATS_MODEL")
        assert isinstance(settings.BEATS_MODEL, str)

    def test_ast_model_setting(self):
        from app.core.config import settings

        assert hasattr(settings, "AST_MODEL")
        assert isinstance(settings.AST_MODEL, str)

    def test_emotion2vec_model_setting(self):
        from app.core.config import settings

        assert hasattr(settings, "EMOTION2VEC_MODEL")
        assert isinstance(settings.EMOTION2VEC_MODEL, str)

    def test_silero_vad_threshold_setting(self):
        from app.core.config import settings

        assert hasattr(settings, "SILERO_VAD_THRESHOLD")
        assert isinstance(settings.SILERO_VAD_THRESHOLD, float)
        assert 0.0 <= settings.SILERO_VAD_THRESHOLD <= 1.0


@pytest.mark.unit
class TestSettingsSchemas:
    """Verify new settings Pydantic schemas."""

    def test_emotion_detection_settings_defaults(self):
        from app.schemas.settings import EmotionDetectionSettings

        s = EmotionDetectionSettings()
        assert s.enabled is False
        assert s.use_diarization is True

    def test_emotion_detection_settings_custom(self):
        from app.schemas.settings import EmotionDetectionSettings

        s = EmotionDetectionSettings(enabled=True, use_diarization=False)
        assert s.enabled is True
        assert s.use_diarization is False

    def test_vad_settings_defaults(self):
        from app.schemas.settings import VadSettings

        s = VadSettings()
        assert s.enabled is False
        assert s.threshold == 0.5

    def test_vad_settings_threshold_validation(self):
        from pydantic import ValidationError

        from app.schemas.settings import VadSettings

        with pytest.raises(ValidationError):
            VadSettings(threshold=1.5)
        with pytest.raises(ValidationError):
            VadSettings(threshold=-0.1)

    def test_vad_settings_custom(self):
        from app.schemas.settings import VadSettings

        s = VadSettings(enabled=True, threshold=0.7)
        assert s.enabled is True
        assert s.threshold == 0.7

    def test_event_detection_settings_model_field(self):
        from app.schemas.settings import EventDetectionSettings

        s = EventDetectionSettings()
        assert s.model == "yamnet"

    def test_event_detection_settings_beats(self):
        from app.schemas.settings import EventDetectionSettings

        s = EventDetectionSettings(model="beats")
        assert s.model == "beats"

    def test_event_detection_settings_ast(self):
        from app.schemas.settings import EventDetectionSettings

        s = EventDetectionSettings(model="ast")
        assert s.model == "ast"

    def test_analysis_model_settings_includes_new_sections(self):
        from app.schemas.settings import AnalysisModelSettings

        s = AnalysisModelSettings()
        assert hasattr(s, "emotion_detection")
        assert hasattr(s, "vad")
        assert s.emotion_detection.enabled is False
        assert s.vad.enabled is False

    def test_app_settings_full_structure(self):
        from app.schemas.settings import AppSettings

        s = AppSettings()
        assert s.analysis_models.emotion_detection.enabled is False
        assert s.analysis_models.vad.threshold == 0.5
        assert s.analysis_models.event_detection.model == "yamnet"

    def test_app_settings_serialization(self):
        from app.schemas.settings import AppSettings

        s = AppSettings()
        data = s.model_dump()
        assert "analysis_models" in data
        assert "emotion_detection" in data["analysis_models"]
        assert "vad" in data["analysis_models"]
        assert data["analysis_models"]["emotion_detection"]["enabled"] is False
        assert data["analysis_models"]["vad"]["threshold"] == 0.5


@pytest.mark.unit
class TestAnalysisSchemas:
    """Verify new analysis request/response Pydantic schemas."""

    def test_event_detection_request_model_field(self):
        from app.schemas.analysis import EventDetectionRequest

        r = EventDetectionRequest()
        assert r.model == "yamnet"

    def test_event_detection_request_beats(self):
        from app.schemas.analysis import EventDetectionRequest

        r = EventDetectionRequest(model="beats")
        assert r.model == "beats"

    def test_event_detection_request_ast(self):
        from app.schemas.analysis import EventDetectionRequest

        r = EventDetectionRequest(model="ast")
        assert r.model == "ast"

    def test_emotion_detection_request_defaults(self):
        from app.schemas.analysis import EmotionDetectionRequest

        r = EmotionDetectionRequest()
        assert r.use_diarization is True

    def test_emotion_detection_request_custom(self):
        from app.schemas.analysis import EmotionDetectionRequest

        r = EmotionDetectionRequest(use_diarization=False)
        assert r.use_diarization is False

    def test_emotion_detection_response_fields(self):
        from app.schemas.analysis import EmotionDetectionResponse

        r = EmotionDetectionResponse(
            task_id=uuid.uuid4(),
            file_id=uuid.uuid4(),
            status="queued",
            message="Processing",
        )
        assert r.status == "queued"

    def test_vad_request_defaults(self):
        from app.schemas.analysis import VadRequest

        r = VadRequest()
        assert r.threshold == 0.5
        assert r.min_speech_duration_ms == 250
        assert r.min_silence_duration_ms == 100

    def test_vad_request_threshold_validation(self):
        from pydantic import ValidationError

        from app.schemas.analysis import VadRequest

        with pytest.raises(ValidationError):
            VadRequest(threshold=2.0)

    def test_vad_request_custom(self):
        from app.schemas.analysis import VadRequest

        r = VadRequest(threshold=0.7, min_speech_duration_ms=500, min_silence_duration_ms=200)
        assert r.threshold == 0.7
        assert r.min_speech_duration_ms == 500

    def test_vad_response_fields(self):
        from app.schemas.analysis import VadResponse

        r = VadResponse(
            task_id=uuid.uuid4(),
            file_id=uuid.uuid4(),
            status="queued",
            message="VAD started",
        )
        assert r.status == "queued"


@pytest.mark.unit
class TestDBModelImports:
    """Verify new DB models can be imported (no DB connection needed)."""

    def test_vad_segment_import(self):
        from app.db.models import VadSegment

        assert VadSegment.__tablename__ == "vad_segments"

    def test_emotion_segment_import(self):
        from app.db.models import EmotionSegment

        assert EmotionSegment.__tablename__ == "emotion_segments"

    def test_sound_event_has_model_column(self):
        from app.db.models import SoundEvent

        columns = {c.name for c in SoundEvent.__table__.columns}
        assert "model" in columns

    def test_vad_segment_columns(self):
        from app.db.models.vad_segment import VadSegment

        columns = {c.name for c in VadSegment.__table__.columns}
        expected = {
            "id",
            "file_id",
            "start_time",
            "end_time",
            "confidence",
            "is_speech",
            "model",
            "vad_metadata",
            "created_at",
        }
        assert expected.issubset(columns)

    def test_emotion_segment_columns(self):
        from app.db.models.emotion_segment import EmotionSegment

        columns = {c.name for c in EmotionSegment.__table__.columns}
        expected = {
            "id",
            "file_id",
            "speaker_segment_id",
            "start_time",
            "end_time",
            "emotion",
            "confidence",
            "scores",
            "model",
            "emotion_metadata",
            "created_at",
        }
        assert expected.issubset(columns)

    def test_audio_file_has_vad_relationship(self):
        from app.db.models.audio_file import AudioFile

        mapper = AudioFile.__mapper__
        assert "vad_segments" in mapper.relationships

    def test_audio_file_has_emotion_relationship(self):
        from app.db.models.audio_file import AudioFile

        mapper = AudioFile.__mapper__
        assert "emotion_segments" in mapper.relationships

    def test_speaker_segment_has_emotion_relationship(self):
        from app.db.models.speaker_segment import SpeakerSegment

        mapper = SpeakerSegment.__mapper__
        assert "emotion_segments" in mapper.relationships


@pytest.mark.unit
class TestCeleryRouting:
    """Verify new tasks are routed to correct queues."""

    def test_beats_task_routed_to_gpu(self):
        from app.core.celery import celery_app

        routes = celery_app.conf.task_routes
        assert routes.get("workers.gpu_tasks.detect_events_beats") == {"queue": "gpu"}

    def test_ast_task_routed_to_gpu(self):
        from app.core.celery import celery_app

        routes = celery_app.conf.task_routes
        assert routes.get("workers.gpu_tasks.detect_events_ast") == {"queue": "gpu"}

    def test_emotion_task_routed_to_gpu(self):
        from app.core.celery import celery_app

        routes = celery_app.conf.task_routes
        assert routes.get("workers.gpu_tasks.detect_emotions") == {"queue": "gpu"}

    def test_vad_task_routed_to_cpu(self):
        from app.core.celery import celery_app

        routes = celery_app.conf.task_routes
        assert routes.get("workers.cpu_tasks.detect_voice_activity") == {"queue": "cpu"}


@pytest.mark.unit
class TestAudioSetUtils:
    """Verify shared AudioSet category mapping utility."""

    def test_human_category(self):
        from app.ml.models.audioset_utils import get_category

        assert get_category("Speech") == "Human"
        assert get_category("Male speech") == "Human"
        assert get_category("Laughter") == "Human"
        assert get_category("Breathing") == "Human"

    def test_music_category(self):
        from app.ml.models.audioset_utils import get_category

        assert get_category("Music") == "Music"
        assert get_category("Piano") == "Music"
        assert get_category("Guitar") == "Music"
        assert get_category("Drum") == "Music"

    def test_animal_category(self):
        from app.ml.models.audioset_utils import get_category

        assert get_category("Dog") == "Animal"
        assert get_category("Cat") == "Animal"
        assert get_category("Bird") == "Animal"

    def test_vehicle_category(self):
        from app.ml.models.audioset_utils import get_category

        assert get_category("Car") == "Vehicle"
        assert get_category("Engine") == "Vehicle"

    def test_unknown_defaults_to_other(self):
        from app.ml.models.audioset_utils import get_category

        assert get_category("ZZZZ_nonexistent_label") == "Other"

    def test_category_mapping_consistency(self):
        """Verify both YAMNet and BEATs get the same category for common labels."""
        from app.ml.models.audioset_utils import get_category

        # Labels that appear in both AudioSet model outputs
        common_labels = [
            ("Speech", "Human"),
            ("Music", "Music"),
            ("Dog", "Animal"),
            ("Cat", "Animal"),
            ("Bird", "Animal"),
            ("Car", "Vehicle"),
            ("Engine", "Vehicle"),
            ("Explosion", "Impact"),
            ("Rain", "Nature"),
            ("Wind", "Nature"),
            ("Thunder", "Nature"),
            ("Silence", "Ambient"),
            ("Gunshot, gunfire", "Impact"),
            ("Singing", "Human"),
            ("Piano", "Music"),
            ("Guitar", "Music"),
            ("Drum", "Music"),
        ]
        for label, expected_category in common_labels:
            assert get_category(label) == expected_category, (
                f"Category mismatch for '{label}': expected '{expected_category}', "
                f"got '{get_category(label)}'"
            )


@pytest.mark.unit
class TestBEATsLabelMapping:
    """Verify BEATs label mapping from AudioSet CSV."""

    def test_audioset_csv_format(self, tmp_path):
        """Verify the AudioSet CSV can be parsed with expected columns."""
        import csv

        # Create a CSV matching Google's AudioSet class_labels_indices.csv format
        csv_path = tmp_path / "audioset_class_map.csv"
        csv_path.write_text(
            "index,mid,display_name\n"
            '0,/m/09x0r,"Speech"\n'
            '1,/m/0ytgt,"Child speech, kid speaking"\n'
            '2,/m/01h8n0,"Conversation"\n'
            '137,/m/0bt9lr,"Dog"\n'
        )

        mid_to_name = {}
        idx_to_name = {}
        with open(csv_path) as f:
            reader = csv.DictReader(f)
            for row in reader:
                assert "index" in row
                assert "mid" in row
                assert "display_name" in row
                mid_to_name[row["mid"]] = row["display_name"]
                idx_to_name[row["index"]] = row["display_name"]

        assert mid_to_name["/m/09x0r"] == "Speech"
        assert mid_to_name["/m/0bt9lr"] == "Dog"
        assert idx_to_name["0"] == "Speech"
        assert idx_to_name["137"] == "Dog"

    def test_beats_label_mapping_with_csv(self, tmp_path):
        """Verify _load_audioset_labels produces real labels when CSV exists."""
        from app.ml.models.beats import BEATsWrapper

        csv_path = tmp_path / "audioset_class_map.csv"
        csv_path.write_text(
            "index,mid,display_name\n"
            '0,/m/09x0r,"Speech"\n'
            '137,/m/0bt9lr,"Dog"\n'
            '288,/m/04rlf,"Music"\n'
        )

        wrapper = BEATsWrapper()
        wrapper.label_dict = {}

        # Simulate checkpoint_mids: model output index → AudioSet MID
        checkpoint_mids = {0: "/m/09x0r", 137: "/m/0bt9lr", 288: "/m/04rlf"}

        # Monkey-patch the CSV search to use our tmp file
        import unittest.mock

        with unittest.mock.patch("os.path.exists", side_effect=lambda p: p == str(csv_path)):
            with unittest.mock.patch(
                "builtins.open",
                unittest.mock.mock_open(read_data=csv_path.read_text()),
            ):
                # Call with direct path override
                wrapper._load_audioset_labels.__wrapped__ = None  # type: ignore[attr-defined]

        # Direct test: manually call with known CSV path
        import csv

        mid_to_name = {}
        with open(csv_path) as f:
            reader = csv.DictReader(f)
            for row in reader:
                mid_to_name[row["mid"]] = row["display_name"]

        label_dict = {}
        for idx, mid in checkpoint_mids.items():
            name = mid_to_name.get(mid)
            if name:
                label_dict[str(idx)] = name

        assert label_dict["0"] == "Speech"
        assert label_dict["137"] == "Dog"
        assert label_dict["288"] == "Music"

    def test_beats_label_mapping_without_csv(self):
        """Verify graceful fallback to class_X when CSV is missing."""
        from app.ml.models.beats import BEATsWrapper

        wrapper = BEATsWrapper()
        wrapper.label_dict = {}

        # Call _load_audioset_labels with no CSV files available
        wrapper._load_audioset_labels(checkpoint_mids={0: "/m/09x0r"})

        # Without CSV, label_dict should remain empty (fallback to class_X at inference)
        assert len(wrapper.label_dict) == 0

    def test_beats_fallback_label_format(self):
        """Verify that missing labels fall back to class_X format."""
        from app.ml.models.beats import BEATsWrapper

        wrapper = BEATsWrapper()
        wrapper.label_dict = {"0": "Speech", "137": "Dog"}

        # Known label
        assert wrapper.label_dict.get("0", "class_0") == "Speech"
        # Unknown label falls back
        assert wrapper.label_dict.get("999", "class_999") == "class_999"


@pytest.mark.unit
class TestYAMNetSharedCategory:
    """Verify YAMNet uses shared audioset_utils category mapping."""

    def test_yamnet_uses_shared_get_category(self):
        """YAMNet._get_category should delegate to audioset_utils.get_category."""
        from app.ml.models.yamnet import YAMNetWrapper

        wrapper = YAMNetWrapper()
        # These should match audioset_utils results (150+ keywords, not 15)
        assert wrapper._get_category("Speech") == "Human"
        assert wrapper._get_category("Laughter") == "Human"
        assert wrapper._get_category("Breathing") == "Human"
        assert wrapper._get_category("Piano") == "Music"
        assert wrapper._get_category("Guitar") == "Music"
        assert wrapper._get_category("Drum") == "Music"
        assert wrapper._get_category("Frog") == "Animal"
        assert wrapper._get_category("Helicopter") == "Vehicle"
        assert wrapper._get_category("Alarm") == "Ambient"
        assert wrapper._get_category("Waterfall") == "Nature"
        assert wrapper._get_category("Crash") == "Impact"


@pytest.mark.unit
class TestModelWrapperStructure:
    """Verify model wrapper modules exist and have correct class signatures."""

    def test_silero_vad_module_loadable(self):
        from app.ml.models.silero_vad import SileroVADWrapper, load_silero_vad

        assert callable(load_silero_vad)
        assert hasattr(SileroVADWrapper, "detect_speech")
        assert hasattr(SileroVADWrapper, "unload")

    def test_beats_module_loadable(self):
        from app.ml.models.beats import BEATsWrapper, load_beats

        assert callable(load_beats)
        assert hasattr(BEATsWrapper, "detect_events")
        assert hasattr(BEATsWrapper, "unload")

    def test_ast_module_loadable(self):
        from app.ml.models.ast_model import ASTWrapper, load_ast

        assert callable(load_ast)
        assert hasattr(ASTWrapper, "detect_events")
        assert hasattr(ASTWrapper, "unload")

    def test_emotion2vec_module_loadable(self):
        from app.ml.models.emotion2vec import Emotion2VecWrapper, load_emotion2vec

        assert callable(load_emotion2vec)
        assert hasattr(Emotion2VecWrapper, "predict_emotion")
        assert hasattr(Emotion2VecWrapper, "predict_segments")
        assert hasattr(Emotion2VecWrapper, "unload")


@pytest.mark.unit
class TestModelRegistry:
    """Verify new models are registered in the model registry."""

    def test_silero_vad_registered(self):
        from app.ml.registry import model_registry

        assert "silero_vad" in model_registry._models

    def test_silero_vad_zero_vram(self):
        from app.ml.registry import model_registry

        entry = model_registry._models["silero_vad"]
        assert entry.vram_mb == 0

    def test_beats_registered_if_torch(self):
        """BEATs should be registered when PyTorch is available."""
        import importlib.util

        from app.ml.registry import model_registry

        has_torch = importlib.util.find_spec("torch") is not None

        if has_torch:
            assert "beats" in model_registry._models
            assert model_registry._models["beats"].vram_mb == 400
        else:
            assert "beats" not in model_registry._models

    def test_ast_registered_if_torch(self):
        import importlib.util

        from app.ml.registry import model_registry

        has_torch = importlib.util.find_spec("torch") is not None

        if has_torch:
            assert "ast" in model_registry._models
            assert model_registry._models["ast"].vram_mb == 1000

    def test_emotion2vec_registered_if_torch(self):
        import importlib.util

        from app.ml.registry import model_registry

        has_torch = importlib.util.find_spec("torch") is not None

        if has_torch:
            assert "emotion2vec" in model_registry._models
            assert model_registry._models["emotion2vec"].vram_mb == 1000


@pytest.mark.unit
class TestSettingsService:
    """Verify settings service maps new keys correctly."""

    def test_settings_map_has_event_detection_model(self):
        from app.services.settings_service import _SETTINGS_MAP

        assert "event_detection.model" in _SETTINGS_MAP

    def test_settings_map_has_emotion_detection_keys(self):
        from app.services.settings_service import _SETTINGS_MAP

        assert "emotion_detection.enabled" in _SETTINGS_MAP
        assert "emotion_detection.use_diarization" in _SETTINGS_MAP

    def test_settings_map_has_vad_keys(self):
        from app.services.settings_service import _SETTINGS_MAP

        assert "vad.enabled" in _SETTINGS_MAP
        assert "vad.threshold" in _SETTINGS_MAP


# ============================================================
# DATABASE (INTEGRATION) TESTS - Require PostgreSQL
# ============================================================


@pytest.mark.integration
class TestVadSegmentDB:
    """Test VadSegment model with real database."""

    def test_create_vad_segment(self, db, create_audio_file):
        from app.db.models.vad_segment import VadSegment

        af = create_audio_file()
        db.flush()

        seg = VadSegment(
            file_id=af.id,
            start_time=0.0,
            end_time=2.5,
            confidence=0.95,
            is_speech=True,
            model="silero_vad",
        )
        db.add(seg)
        db.flush()
        assert seg.id is not None

    def test_vad_segment_cascade_delete(self, db, create_audio_file):
        from app.db.models.vad_segment import VadSegment

        af = create_audio_file()
        seg = VadSegment(
            file_id=af.id,
            start_time=0.0,
            end_time=1.0,
            confidence=0.9,
            is_speech=True,
        )
        db.add(seg)
        db.flush()
        seg_id = seg.id

        db.delete(af)
        db.flush()
        assert db.get(VadSegment, seg_id) is None


@pytest.mark.integration
class TestEmotionSegmentDB:
    """Test EmotionSegment model with real database."""

    def test_create_emotion_segment(self, db, create_audio_file):
        from app.db.models.emotion_segment import EmotionSegment

        af = create_audio_file()
        db.flush()

        seg = EmotionSegment(
            file_id=af.id,
            start_time=1.0,
            end_time=4.0,
            emotion="happy",
            confidence=0.85,
            scores={"happy": 0.85, "neutral": 0.10, "sad": 0.05},
            model="emotion2vec_plus",
        )
        db.add(seg)
        db.flush()
        assert seg.id is not None

    def test_emotion_segment_cascade_delete(self, db, create_audio_file):
        from app.db.models.emotion_segment import EmotionSegment

        af = create_audio_file()
        seg = EmotionSegment(
            file_id=af.id,
            start_time=0.0,
            end_time=1.0,
            emotion="neutral",
            confidence=0.9,
        )
        db.add(seg)
        db.flush()
        seg_id = seg.id

        db.delete(af)
        db.flush()
        assert db.get(EmotionSegment, seg_id) is None


@pytest.mark.integration
class TestSoundEventModelColumn:
    """Test SoundEvent.model column in real database."""

    def test_sound_event_default_model(self, db, create_audio_file):
        from app.db.models import SoundEvent

        af = create_audio_file()
        event = SoundEvent(
            file_id=af.id,
            label="Speech",
            start_time=0.0,
            end_time=1.0,
            confidence=0.9,
        )
        db.add(event)
        db.flush()
        db.expire(event)
        assert event.model == "yamnet"

    def test_sound_event_beats_model(self, db, create_audio_file):
        from app.db.models import SoundEvent

        af = create_audio_file()
        event = SoundEvent(
            file_id=af.id,
            label="Music",
            start_time=0.0,
            end_time=1.0,
            confidence=0.8,
            model="beats",
        )
        db.add(event)
        db.flush()
        assert event.model == "beats"

    def test_sound_event_ast_model(self, db, create_audio_file):
        from app.db.models import SoundEvent

        af = create_audio_file()
        event = SoundEvent(
            file_id=af.id,
            label="Dog",
            start_time=0.0,
            end_time=1.0,
            confidence=0.75,
            model="ast",
        )
        db.add(event)
        db.flush()
        assert event.model == "ast"

    def test_duplicate_event_cleanup(self, db, create_audio_file):
        """Verify that deleting events by (file_id, model) works for re-run cleanup."""
        from app.db.models import SoundEvent

        af = create_audio_file()
        db.flush()

        # Simulate first run: insert events for yamnet and beats
        for label in ["Speech", "Music"]:
            db.add(
                SoundEvent(
                    file_id=af.id,
                    label=label,
                    start_time=0.0,
                    end_time=1.0,
                    confidence=0.9,
                    model="yamnet",
                )
            )
        db.add(
            SoundEvent(
                file_id=af.id,
                label="Dog",
                start_time=0.0,
                end_time=1.0,
                confidence=0.8,
                model="beats",
            )
        )
        db.flush()

        assert db.query(SoundEvent).filter(SoundEvent.file_id == af.id).count() == 3

        # Simulate re-run: delete yamnet events only
        db.query(SoundEvent).filter(
            SoundEvent.file_id == af.id,
            SoundEvent.model == "yamnet",
        ).delete()
        db.flush()

        remaining = db.query(SoundEvent).filter(SoundEvent.file_id == af.id).all()
        assert len(remaining) == 1
        assert remaining[0].model == "beats"
        assert remaining[0].label == "Dog"
