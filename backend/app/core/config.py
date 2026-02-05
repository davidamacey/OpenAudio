"""
OpenAudio Configuration Module

Pydantic Settings class for managing all environment variables and configuration.
"""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    All settings can be overridden via environment variables or a .env file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "OpenAudio"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"

    # API Server
    API_HOST: str = "0.0.0.0"  # nosec B104
    API_PORT: int = 8000
    API_WORKERS: int = 4

    # CORS
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:8080"]
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    # Database (PostgreSQL)
    DATABASE_URL: str = "postgresql://openaudio:openaudio@localhost:5432/openaudio"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20
    DATABASE_POOL_TIMEOUT: int = 30
    DATABASE_ECHO: bool = False

    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: str | None = None

    @property
    def REDIS_URL(self) -> str:
        if self.REDIS_PASSWORD:
            return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    # Celery
    CELERY_BROKER_URL: str = Field(default="")
    CELERY_RESULT_BACKEND: str = Field(default="")
    CELERY_TASK_SERIALIZER: str = "json"
    CELERY_RESULT_SERIALIZER: str = "json"
    CELERY_ACCEPT_CONTENT: list[str] = Field(default_factory=lambda: ["json"])
    CELERY_TASK_TIME_LIMIT: int = 3600  # 1 hour
    CELERY_TASK_SOFT_TIME_LIMIT: int = 3300  # 55 minutes
    CELERY_WORKER_PREFETCH_MULTIPLIER: int = 1

    @field_validator("CELERY_BROKER_URL", mode="before")
    @classmethod
    def set_celery_broker(cls, v, info):
        if v:
            return v
        # Build from Redis settings
        redis_password = info.data.get("REDIS_PASSWORD")
        redis_host = info.data.get("REDIS_HOST", "localhost")
        redis_port = info.data.get("REDIS_PORT", 6379)
        if redis_password:
            return f"redis://:{redis_password}@{redis_host}:{redis_port}/0"
        return f"redis://{redis_host}:{redis_port}/0"

    @field_validator("CELERY_RESULT_BACKEND", mode="before")
    @classmethod
    def set_celery_backend(cls, v, info):
        if v:
            return v
        # Build from Redis settings
        redis_password = info.data.get("REDIS_PASSWORD")
        redis_host = info.data.get("REDIS_HOST", "localhost")
        redis_port = info.data.get("REDIS_PORT", 6379)
        if redis_password:
            return f"redis://:{redis_password}@{redis_host}:{redis_port}/1"
        return f"redis://{redis_host}:{redis_port}/1"

    # MinIO
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_SECURE: bool = False
    MINIO_BUCKET_AUDIO: str = "openaudio-audio"
    MINIO_BUCKET_EXPORTS: str = "openaudio-exports"
    MINIO_BUCKET_TEMP: str = "openaudio-temp"

    # OpenSearch
    OPENSEARCH_HOST: str = "localhost"
    OPENSEARCH_PORT: int = 9200
    OPENSEARCH_USER: str = "admin"
    OPENSEARCH_PASSWORD: str = "admin"
    OPENSEARCH_VERIFY_CERTS: bool = False
    OPENSEARCH_SPEAKER_INDEX: str = "openaudio-speakers"
    OPENSEARCH_EVENT_INDEX: str = "openaudio-events"
    OPENSEARCH_AUDIO_INDEX: str = "openaudio-audio"

    # HuggingFace
    HF_TOKEN: str | None = None
    HF_HOME: str = "./checkpoints"

    # Model Cache
    MODEL_CACHE_DIR: str = "./checkpoints"
    TORCH_HOME: str = "./checkpoints"
    TRANSFORMERS_CACHE: str = "./checkpoints"

    # GPU Settings
    CUDA_VISIBLE_DEVICES: str | None = None
    GPU_MEMORY_FRACTION: float = 0.9
    USE_FP16: bool = True
    USE_BF16: bool = False

    # File Storage
    UPLOAD_DIR: str = "./uploads"
    OUTPUT_DIR: str = "./outputs"
    MAX_UPLOAD_SIZE_MB: int = 500
    ALLOWED_AUDIO_EXTENSIONS: list[str] = Field(
        default_factory=lambda: [".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".wma"]
    )
    ALLOWED_VIDEO_EXTENSIONS: list[str] = Field(
        default_factory=lambda: [".mp4", ".mkv", ".avi", ".mov", ".webm"]
    )

    # Audio Processing
    AUDIO_SAMPLE_RATE: int = 16000
    AUDIO_CHANNELS: int = 1
    AUDIO_BIT_DEPTH: int = 16
    MAX_AUDIO_DURATION_SECONDS: int = 7200  # 2 hours
    CHUNK_DURATION_SECONDS: int = 30

    # PyAnnote Diarization
    PYANNOTE_MODEL: str = "pyannote/speaker-diarization-community-1"
    PYANNOTE_EMBEDDING_MODEL: str = "pyannote/wespeaker-voxceleb-resnet34-LM"
    DIARIZATION_MIN_SPEAKERS: int = 1
    DIARIZATION_MAX_SPEAKERS: int = 20

    # Speaker Clustering
    SPEAKER_SIMILARITY_THRESHOLD: float = 0.7
    SPEAKER_MIN_SEGMENT_DURATION: float = 0.5
    SPEAKER_EMBEDDING_AGGREGATION: str = "mean"  # mean, median, or weighted

    # Sound Event Detection
    YAMNET_CONFIDENCE_THRESHOLD: float = 0.3
    CLAP_SIMILARITY_THRESHOLD: float = 0.5
    EVENT_MIN_DURATION: float = 0.1
    EVENT_MERGE_THRESHOLD: float = 0.3

    # Source Separation
    DEMUCS_MODEL: str = "htdemucs"
    DEMUCS_SHIFTS: int = 1
    DEMUCS_OVERLAP: float = 0.25

    # Audio Enhancement
    DEEPFILTER_ATTEN_LIMIT: float = 100.0
    DEEPFILTER_MIN_PROCESSING_BUFFER: int = 2

    # Export Settings
    EXPORT_FORMAT_DEFAULT: str = "wav"
    EXPORT_SAMPLE_RATE_DEFAULT: int = 44100
    EXPORT_BIT_DEPTH_DEFAULT: int = 16

    # Task Settings
    TASK_RESULT_EXPIRES: int = 86400  # 24 hours
    TASK_MAX_RETRIES: int = 3
    TASK_RETRY_DELAY: int = 60  # seconds

    # API Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 60
    RATE_LIMIT_BURST: int = 10

    # Plugin API (OpenTranscribe integration)
    PLUGIN_API_KEY: str | None = None
    OPENTRANSCRIBE_URL: str | None = None


@lru_cache
def get_settings() -> Settings:
    """
    Get cached settings instance.

    Returns:
        Settings instance with configuration loaded from environment.
    """
    return Settings()


# Global settings instance
settings = get_settings()
