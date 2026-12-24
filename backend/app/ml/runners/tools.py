"""Catalog entries for the two CPU tools that hold no model in memory: Olaf (fingerprints) and Praat
through Parselmouth (the voice measures of a selection). Loading is a no-op; the revision names the exact build."""

from __future__ import annotations

import importlib.util
from importlib.metadata import PackageNotFoundError, version

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.runners._common import MissingModel, file_revision
from app.sound import olaf


class OlafFingerprinter:
    key = "olaf"
    task = ModelTask.fingerprint
    licence = "AGPL-3.0"
    vram_gb = 0.0

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def revision(self) -> str:
        try:
            return file_revision(olaf.binary())
        except olaf.OlafError as exc:
            raise MissingModel(str(exc)) from exc

    def load(self) -> None:
        try:
            olaf.binary()
        except olaf.OlafError as exc:
            raise MissingModel(str(exc)) from exc

    def unload(self) -> None:
        return None


class PraatVoice:
    key = "praat-parselmouth"
    task = ModelTask.voice
    licence = "GPL-3.0"
    vram_gb = 0.0

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def revision(self) -> str:
        try:
            return f"praat-parselmouth-{version('praat-parselmouth')}"
        except PackageNotFoundError as exc:
            raise MissingModel("praat-parselmouth is not installed in this image") from exc

    def load(self) -> None:
        if importlib.util.find_spec("parselmouth") is None:
            raise MissingModel("praat-parselmouth is not installed in this image")

    def unload(self) -> None:
        return None
