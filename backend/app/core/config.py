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
        default_factory=lambda: [
            "http://localhost:5473",
            "http://localhost:3000",
            "http://localhost:8080",
        ]
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    # Database (PostgreSQL)
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "openaudio"
    POSTGRES_DB: str = "openaudio"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20
    DATABASE_POOL_TIMEOUT: int = 30
    DATABASE_ECHO: bool = False

    @property
    def DATABASE_URL(self) -> str:
        return f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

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
    MINIO_HOST: str = "localhost"
    MINIO_PORT: int = 9000
    MINIO_ROOT_USER: str = "minioadmin"
    MINIO_ROOT_PASSWORD: str = "minioadmin"
    MINIO_SECURE: bool = False
    MINIO_BUCKET_AUDIO: str = "openaudio-audio"
    MINIO_BUCKET_EXPORTS: str = "openaudio-exports"
    MINIO_BUCKET_TEMP: str = "openaudio-temp"
    MINIO_PUBLIC_URL: str = ""  # Browser-accessible MinIO URL (e.g. http://localhost:5478)
    MINIO_PUBLISHED_PORT: int = 5478  # Host port for MinIO API access

    @property
    def MINIO_ENDPOINT(self) -> str:
        return f"{self.MINIO_HOST}:{self.MINIO_PORT}"

    @property
    def MINIO_ACCESS_KEY(self) -> str:
        return self.MINIO_ROOT_USER

    @property
    def MINIO_SECRET_KEY(self) -> str:
        return self.MINIO_ROOT_PASSWORD

    @property
    def MINIO_BROWSER_ENDPOINT(self) -> str:
        """URL that browsers can use to access MinIO (for presigned URLs)."""
        if self.MINIO_PUBLIC_URL:
            return self.MINIO_PUBLIC_URL.rstrip("/")
        # Default: localhost with published port
        scheme = "https" if self.MINIO_SECURE else "http"
        return f"{scheme}://localhost:{self.MINIO_PUBLISHED_PORT}"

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
    HF_HOME: str = "./models"

    # Model Cache
    MODEL_CACHE_DIR: str = "./models"
    TORCH_HOME: str = "./models"
    TRANSFORMERS_CACHE: str = "./models"

    # GPU Settings
    CUDA_VISIBLE_DEVICES: str | None = None
    GPU_MEMORY_FRACTION: float = 0.9
    USE_FP16: bool = True
    USE_BF16: bool = False

    # File Storage
    UPLOAD_DIR: str = "./uploads"
    OUTPUT_DIR: str = "./outputs"
    MAX_UPLOAD_SIZE_MB: int = 2048
    ALLOWED_AUDIO_EXTENSIONS: list[str] = Field(
        default_factory=lambda: [".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".wma"]
    )
    ALLOWED_VIDEO_EXTENSIONS: list[str] = Field(
        default_factory=lambda: [".mp4", ".mkv", ".avi", ".mov", ".webm"]
    )

    # Auto-Processing on Upload (hardcoded backend behavior)
    # These are product features, not user preferences
    AUTO_PROCESS_ON_UPLOAD: bool = True
    AUTO_EXTRACT_CLAP_EMBEDDINGS: bool = True  # Required for SAM Audio text search
    AUTO_DETECT_EVENTS: bool = True
    AUTO_EVENT_DETECTION_MODEL: str = "yamnet"  # beats, yamnet, or ast
    AUTO_DIARIZATION: bool = True
    AUTO_EMOTION_DETECTION: bool = True
    AUTO_VAD: bool = True  # Fast CPU-only processing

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
    CLAP_CHECKPOINT_PATH: str | None = None
    EVENT_MIN_DURATION: float = 0.1
    EVENT_MERGE_THRESHOLD: float = 0.3

    # BEATs Model
    BEATS_MODEL: str = "BEATs_iter3_plus_AS2M"

    # AST Model
    AST_MODEL: str = "MIT/ast-finetuned-audioset-10-10-0.4593"

    # Emotion2Vec+ Model
    EMOTION2VEC_MODEL: str = "iic/emotion2vec_plus_large"

    # Silero VAD
    SILERO_VAD_THRESHOLD: float = 0.5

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

    # Authentication
    AUTH_ENABLED: bool = False

    # JWT Authentication
    JWT_SECRET_KEY: str = "CHANGE_ME_auto_generated_on_install"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Account Lockout (FedRAMP AC-7)
    ACCOUNT_LOCKOUT_THRESHOLD: int = 5
    ACCOUNT_LOCKOUT_DURATIONS: list[int] = Field(
        default_factory=lambda: [15, 30, 60, 1440]  # Progressive: 15m, 30m, 1h, 24h
    )

    # Password Policy (FedRAMP IA-5)
    PASSWORD_MIN_LENGTH: int = 12
    PASSWORD_REQUIRE_UPPERCASE: bool = True
    PASSWORD_REQUIRE_LOWERCASE: bool = True
    PASSWORD_REQUIRE_DIGIT: bool = True
    PASSWORD_REQUIRE_SPECIAL: bool = True

    # First Admin Auto-Create
    DEFAULT_ADMIN_EMAIL: str = "admin@openaudio.local"
    DEFAULT_ADMIN_PASSWORD: str = "OpenAudio@2025!"  # Default dev password

    # API Key Encryption
    ENCRYPTION_KEY: str = "CHANGE_ME_auto_generated_on_install"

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
