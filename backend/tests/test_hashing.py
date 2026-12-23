"""One file hash for integrity checks and model revisions (hardening item 11)."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from app.core.hashing import sha256_file
from app.ml.runners._common import file_revision


def test_the_hash_of_a_file_and_the_revision_made_from_it(tmp_path: Path) -> None:
    data = b"weights" * 500_000  # more than one read
    path = tmp_path / "model.onnx"
    path.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    assert sha256_file(path) == digest
    assert file_revision(path) == f"sha256:{digest[:16]}"


def test_a_replaced_model_file_gets_a_new_revision(tmp_path: Path) -> None:
    path = tmp_path / "model.onnx"
    path.write_bytes(b"old weights")
    before = file_revision(path)
    mtime_ns = path.stat().st_mtime_ns
    path.write_bytes(b"new weights")  # the same size
    os.utime(path, ns=(mtime_ns + 1, mtime_ns + 1))
    assert file_revision(path) == f"sha256:{hashlib.sha256(b'new weights').hexdigest()[:16]}"
    assert file_revision(path) != before
