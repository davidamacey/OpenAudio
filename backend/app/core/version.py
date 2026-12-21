"""The release version, from the repository's VERSION file (the image copies it next to backend/)."""

from __future__ import annotations

from pathlib import Path

VERSION_FILE = Path(__file__).resolve().parents[3] / "VERSION"


def app_version() -> str:
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"
