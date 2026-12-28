"""Settings read from the environment (docs/design/revival_plan.md section 3.1).

Only variables some code reads live here. PostgreSQL and Redis are reached inside the compose network on
their standard ports; POSTGRES_PORT and REDIS_PORT in `.env` are host-published ports and are not read.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import quote

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.core.engine_address import host_port

# LISTEN_LAYOUT, as scripts/cards.sh writes it; empty or `auto`: setup has not decided yet.
ListenLayout = Literal[
    "",
    "auto",
    "own",
    "shared",
    "off",
    "off_no_room",
    "off_need_unknown",
    "off_sound_card",
    "off_shared_engine",
]

# Values that setup scripts and old examples used. A deployment that still carries one was never set up.
_PLACEHOLDERS = frozenset(
    {"", "changeme", "change_me", "password", "postgres", "openaudio", "minioadmin", "secret"}
)


def _is_placeholder(value: str) -> bool:
    lowered = value.strip().lower()
    return (
        lowered in _PLACEHOLDERS
        or lowered.startswith("change_me")
        or lowered.startswith("changeme")
    )


class Settings(BaseSettings):
    # An error of a rule about several settings would quote them all, passwords among them.
    model_config = SettingsConfigDict(
        case_sensitive=False, extra="ignore", hide_input_in_errors=True
    )

    api_token: str = ""
    public_base_url: str = "http://localhost:5473"
    cors_allow_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5473", "http://localhost:5173"]
    )
    # Host names a browser may use besides localhost, IP literals, the compose names and the host of
    # PUBLIC_BASE_URL (app/api/browser_guard.py). setup-openaudio.sh writes this machine's names.
    allowed_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Prefixes the container names and the Open WebUI alias (<name>-api), which a browser may also use.
    compose_project_name: str = "openaudio"

    postgres_host: str = "postgres"
    postgres_user: str = "openaudio"
    postgres_password: str
    postgres_db: str = "openaudio"

    # Seconds. Requests are cut short; workers and CLI jobs get longer; migrations have no statement
    # or lock timeout (app/db/session.py).
    db_connect_timeout_s: int = Field(default=5, gt=0)
    db_statement_timeout_s: int = Field(default=30, gt=0)
    db_lock_timeout_s: int = Field(default=5, gt=0)
    db_worker_statement_timeout_s: int = Field(default=600, gt=0)
    db_worker_lock_timeout_s: int = Field(default=60, gt=0)

    redis_host: str = "redis"
    redis_password: str

    model_store_dir: Path = Path("/models")
    emotion2vec_dir: Path = Path("/models/emotion2vec_plus_large")
    dpdfnet_dir: Path = Path("/models/dpdfnet")
    silero_vad_path: Path = Path("/models/silero/silero_vad.onnx")

    media_dir: Path = Path("/data/media")
    scratch_dir: Path = Path("/data/scratch")

    # For the status feed: the number of the host card, none for a card named otherwise or no card.
    gpu_device_id: int | None = None
    # The GPU worker's own card, when it is not GPU_DEVICE_ID.
    listen_gpu_device_id: str = ""
    # Where setup put the model that hears audio questions; `off...` says why it runs nowhere (scripts/cards.sh).
    listen_layout: ListenLayout = ""
    gpu_memory_limit_gb: float | None = None
    model_idle_timeout: int = 300
    # Load the search model when the worker starts (the query worker), so no search waits for it.
    query_preload: bool = False

    # GPU_DEVICE_ID as the launcher reads it: `none` starts neither the GPU worker nor an audio engine here.
    gpu_choice: str = Field(default="", validation_alias="GPU_DEVICE_ID")

    # The audio engine's gRPC address (http://ot-engine:8711); no engine while it is empty. A second engine
    # may do separation and cleaning, with a secret of its own; empty means the same one.
    engine_url: str = ""
    engine_sound_url: str = ""
    engine_sound_secret_file: Path | None = None
    engine_secret_file: Path = Path("/run/secrets/ot_engine_client_openaudio")
    # The engine is that of an OpenTranscribe stack (docker-compose.engine-shared.yml): it runs whatever card this
    # install has, and its models are managed there.
    engine_shared: bool = False
    # Where the engine sees the media volume (/scratch/clients/openaudio in a shared one).
    engine_files_root: str = "/scratch/openaudio"

    # The "read" ask engine: an OpenAI-compatible server (vLLM); off while the URL is empty.
    text_llm_url: str = ""
    text_llm_model: str = ""
    text_llm_api_key: str = ""
    text_llm_timeout_s: float = Field(default=120.0, gt=0)
    text_llm_max_context_chars: int = Field(default=48000, ge=1000)
    ask_max_audio_s: float = Field(default=600.0, gt=0)
    search_timeout_s: float = Field(default=15.0, gt=0)
    # Olaf's LMDB index on the media volume; only the CPU worker writes it.
    fingerprint_dir: Path = Path("/data/media/fingerprints")

    max_upload_mb: int = 2048
    max_audio_seconds: int = 14400
    tool_max_wait_s: int = 120
    job_max_deliveries: int = 2
    # A batch keeps at most this many of its jobs or chains queued or running at once.
    batch_wave_size: int = Field(default=8, ge=1, le=500)

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            origins = [o.strip() for o in value.split(",") if o.strip()]
            if "*" in origins:
                raise ValueError("CORS_ALLOW_ORIGINS must list origins; '*' is refused")
            return origins
        return value

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, value: object) -> object:
        if isinstance(value, str):
            return [h.strip() for h in value.split(",") if h.strip()]
        return value

    @field_validator("postgres_password", "redis_password")
    @classmethod
    def _refuse_placeholder(cls, value: str) -> str:
        if _is_placeholder(value):
            raise ValueError("is empty or a placeholder; run setup-openaudio.sh to generate one")
        return value

    @field_validator("gpu_device_id", mode="before")
    @classmethod
    def _only_a_card_number(cls, value: object) -> object:
        """Docker also takes a card's UUID, and setup writes `none` on a machine without one."""
        return None if isinstance(value, str) and not value.strip().isdigit() else value

    @field_validator("gpu_memory_limit_gb", "engine_sound_secret_file", mode="before")
    @classmethod
    def _empty_is_none(cls, value: object) -> object:
        return None if value == "" else value

    @model_validator(mode="after")
    def _the_second_engine_is_another_one(self) -> Self:
        if not self.engine_sound_url:
            return self
        address = host_port(self.engine_sound_url)
        if self.engine_url and address == host_port(self.engine_url):
            raise ValueError(
                "ENGINE_SOUND_URL and ENGINE_URL are the same engine; for one engine leave ENGINE_SOUND_URL empty"
            )
        secret = self.engine_sound_secret_file
        if secret is None:
            raise ValueError(
                "ENGINE_SOUND_URL is set without ENGINE_SOUND_SECRET_FILE, the file with that engine's secret"
            )
        if secret == self.engine_secret_file:
            raise ValueError(
                "ENGINE_SOUND_SECRET_FILE is the first engine's file; each engine has a secret of its own"
            )
        if not secret.is_file():
            raise ValueError(f"ENGINE_SOUND_SECRET_FILE: there is no file {secret}")
        return self

    @property
    def worker_card(self) -> int | None:
        """The number of the GPU worker's host card, None for a card named otherwise or no card."""
        own = self.listen_gpu_device_id.strip()
        return (int(own) if own.isdigit() else None) if own else self.gpu_device_id

    @property
    def has_engine(self) -> bool:
        """Whether an engine should answer at `engine_url`: known from how this install was started, never
        guessed from a connection that failed. The launcher refuses a card that is not there, so `none` is
        the one way to run without one of our own."""
        return self.engine_shared or self.gpu_choice.strip() != "none"

    @property
    def has_sound_engine(self) -> bool:
        """The same of the engine that separates and cleans: one at an address of its own is not this
        install's, so it is there without a card here."""
        return bool(self.engine_sound_url) or (bool(self.engine_url) and self.has_engine)

    @property
    def database_url(self) -> str:
        user = quote(self.postgres_user, safe="")
        password = quote(self.postgres_password, safe="")
        return (
            f"postgresql+psycopg://{user}:{password}@{self.postgres_host}:5432/"
            f"{quote(self.postgres_db, safe='')}"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://:{quote(self.redis_password, safe='')}@{self.redis_host}:6379/0"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
