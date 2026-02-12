"""
OpenAudio Constants

Constant values used throughout the application.
"""

# PyAnnote v4 Configuration
PYANNOTE_V4_MODEL = "pyannote/speaker-diarization-community-1"
WESPEAKER_MODEL = "pyannote/wespeaker-voxceleb-resnet34-LM"

# Embedding dimensions
EMBEDDING_DIMENSION_V4 = 256  # WeSpeaker embeddings (PyAnnote v4)
EMBEDDING_DIMENSION_V3 = 512  # Legacy pyannote/embedding (PyAnnote v3)
SENTENCE_TRANSFORMER_DIMENSION = 384  # all-MiniLM-L6-v2
CLAP_EMBEDDING_DIMENSION = 512  # CLAP audio embeddings

# Audio processing
DEFAULT_SAMPLE_RATE = 16000
DEFAULT_CHANNELS = 1
MAX_AUDIO_DURATION_SECONDS = 7200  # 2 hours

# YAMNet Classes - Top 50 most common/useful classes
# Full list has 521 classes, this is a curated subset
YAMNET_CLASSES = [
    "Speech",
    "Music",
    "Silence",
    "Vehicle",
    "Car",
    "Motorcycle",
    "Bus",
    "Truck",
    "Train",
    "Aircraft",
    "Helicopter",
    "Engine",
    "Siren",
    "Alarm",
    "Dog",
    "Cat",
    "Bird",
    "Crowd",
    "Applause",
    "Laughter",
    "Crying",
    "Cough",
    "Sneeze",
    "Breathing",
    "Footsteps",
    "Door",
    "Knock",
    "Bell",
    "Telephone",
    "Ringtone",
    "Keyboard",
    "Mouse click",
    "Typing",
    "Water",
    "Rain",
    "Thunder",
    "Wind",
    "Fire",
    "Explosion",
    "Gunshot",
    "Glass",
    "Breaking",
    "Hammer",
    "Saw",
    "Power tool",
    "Microwave",
    "Dishwasher",
    "Vacuum cleaner",
    "Clock",
    "Tick-tock",
]

# Full YAMNet class count
YAMNET_TOTAL_CLASSES = 521


# Task status enum values
class TaskStatus:
    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# Analysis types
class AnalysisType:
    DIARIZATION = "diarization"
    SEPARATION = "separation"
    EVENT_DETECTION = "event_detection"
    ENHANCEMENT = "enhancement"
    FEATURE_EXTRACTION = "feature_extraction"
    SPEAKER_CLUSTERING = "speaker_clustering"
    ALIGNMENT = "alignment"
    EMOTION_DETECTION = "emotion_detection"
    VAD = "vad"


# Event detection models (all use AudioSet 527-class ontology)
EVENT_DETECTION_MODELS = ["yamnet", "beats", "ast"]

# Emotion2Vec+ emotion labels
EMOTION2VEC_LABELS = [
    "angry",
    "disgusted",
    "fearful",
    "happy",
    "neutral",
    "other",
    "sad",
    "surprised",
]


# Export formats
class ExportFormat:
    WAV = "wav"
    MP3 = "mp3"
    FLAC = "flac"
    OGG = "ogg"
    M4A = "m4a"
    AAC = "aac"


# Supported export sample rates
EXPORT_SAMPLE_RATES = [8000, 16000, 22050, 44100, 48000, 96000]

# Supported export bit depths
EXPORT_BIT_DEPTHS = [8, 16, 24, 32]

# Demucs stems
DEMUCS_STEMS = ["drums", "bass", "vocals", "other"]

# CLAP zero-shot categories (common audio categories for classification)
CLAP_DEFAULT_CATEGORIES = [
    "speech",
    "music",
    "environmental sounds",
    "noise",
    "silence",
    "animal sounds",
    "vehicle sounds",
    "human activity",
    "nature sounds",
    "mechanical sounds",
]

# Speaker clustering thresholds
SPEAKER_CLUSTERING_THRESHOLD_STRICT = 0.85
SPEAKER_CLUSTERING_THRESHOLD_NORMAL = 0.70
SPEAKER_CLUSTERING_THRESHOLD_LOOSE = 0.55


# Audio metrics
class AudioMetricType:
    RMS = "rms"
    PEAK = "peak"
    LUFS = "lufs"
    DYNAMIC_RANGE = "dynamic_range"
    SPECTRAL_CENTROID = "spectral_centroid"
    SPECTRAL_BANDWIDTH = "spectral_bandwidth"
    SPECTRAL_ROLLOFF = "spectral_rolloff"
    ZERO_CROSSING_RATE = "zero_crossing_rate"
    MFCC = "mfcc"
    CHROMA = "chroma"
    TEMPO = "tempo"


# File type MIME mappings
AUDIO_MIME_TYPES = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".wma": "audio/x-ms-wma",
}

VIDEO_MIME_TYPES = {
    ".mp4": "video/mp4",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}

# OpenSearch index settings
OPENSEARCH_SPEAKER_INDEX_SETTINGS = {
    "settings": {
        "index": {
            "number_of_shards": 1,
            "number_of_replicas": 0,
            "knn": True,
        }
    }
}

OPENSEARCH_KNN_SETTINGS = {
    "method": {
        "name": "hnsw",
        "space_type": "cosinesimil",
        "engine": "lucene",
        "parameters": {
            "ef_construction": 128,
            "m": 24,
        },
    }
}
