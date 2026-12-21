"""Readiness, model state, system state and analysis settings."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.schemas.system import AnalysisSettings, ModelInfo, Readiness, SystemInfo
from app.storage.base import Storage


def readiness(settings: Settings, store: Storage) -> Readiness:
    raise NotImplementedError


def models(db: Session) -> list[ModelInfo]:
    raise NotImplementedError


def system_info(settings: Settings) -> SystemInfo:
    raise NotImplementedError


def analysis_settings(db: Session) -> AnalysisSettings:
    raise NotImplementedError


def save_analysis_settings(db: Session, body: AnalysisSettings) -> AnalysisSettings:
    raise NotImplementedError
