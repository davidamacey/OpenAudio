"""Settings: placeholder refusal, escaped DSNs, explicit CORS origins."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def make(**overrides: object) -> Settings:
    values: dict[str, object] = {"postgres_password": "s3cret", "redis_password": "r3dis"}
    values.update(overrides)
    return Settings.model_validate(values)


@pytest.mark.parametrize("placeholder", ["", "changeme", "CHANGE_ME_auto_generated", "postgres"])
def test_refuses_a_placeholder_database_password(placeholder: str) -> None:
    with pytest.raises(ValidationError, match="placeholder"):
        make(postgres_password=placeholder)


def test_refuses_an_empty_redis_password() -> None:
    with pytest.raises(ValidationError, match="placeholder"):
        make(redis_password="")


def test_database_url_escapes_the_password() -> None:
    url = make(postgres_password="p@ss/w:rd#1").database_url
    assert "p%40ss%2Fw%3Ard%231@" in url
    assert url.startswith("postgresql+psycopg://")


def test_redis_url_escapes_the_password() -> None:
    assert make(redis_password="a@b").redis_url == "redis://:a%40b@redis:6379/0"


def test_cors_origins_are_a_list_and_star_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "http://a.test, http://b.test")
    assert make().cors_allow_origins == ["http://a.test", "http://b.test"]
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "*")
    with pytest.raises(ValidationError, match="refused"):
        make()


def test_empty_gpu_limit_means_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GPU_MEMORY_LIMIT_GB", "")
    assert make().gpu_memory_limit_gb is None


@pytest.mark.parametrize(
    ("given", "card"), [("2", 2), ("none", None), ("", None), ("GPU-0a1b2c3d", None)]
)
def test_only_a_card_number_is_shown(
    monkeypatch: pytest.MonkeyPatch, given: str, card: int | None
) -> None:
    """Compose passes what Docker selects the card by; an app that refused it would not start."""
    monkeypatch.setenv("GPU_DEVICE_ID", given)
    assert make().gpu_device_id == card
    monkeypatch.delenv("GPU_DEVICE_ID")
    assert make().gpu_device_id is None
