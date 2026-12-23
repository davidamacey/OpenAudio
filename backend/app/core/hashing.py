"""The sha256 of a file, read in pieces. Imports nothing of the app, so any layer may use it.
https://docs.python.org/3/library/hashlib.html#hashlib.file_digest
"""

from __future__ import annotations

import hashlib
from pathlib import Path


def sha256_file(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()
