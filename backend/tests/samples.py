"""Sample audio from scripts/download-samples.py (SAMPLES_DIR, default /app/samples)."""

from __future__ import annotations

import os
from pathlib import Path

SAMPLES = Path(os.environ.get("SAMPLES_DIR", "/app/samples"))


def sample(rel: str) -> Path:
    path = SAMPLES / rel
    assert path.is_file(), f"{path} is missing: run scripts/download-samples.py"
    return path
