"""scripts/gen-engine-proto.sh, the hook that keeps the engine's contract a true copy."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = "scripts/gen-engine-proto.sh"
GENERATED = "backend/app/engine/_gen"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """The files the script reads, in a folder a test may spoil."""
    repo = tmp_path / "repo"
    for name in (SCRIPT, "backend/requirements/dev.in"):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, repo / name)
    for name in ("engine-contract", GENERATED):
        shutil.copytree(ROOT / name, repo / name, ignore=shutil.ignore_patterns("__pycache__"))
    return repo


def run(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    command = [str(repo / SCRIPT), "--python", sys.executable, *args]
    return subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)


def test_the_committed_copy_is_the_recorded_one() -> None:
    result = run(ROOT, "--check")
    assert (result.returncode, result.stderr) == (0, "")


def test_an_edited_copy_fails(repo: Path) -> None:
    proto = repo / "engine-contract/engine.proto"
    proto.write_text(proto.read_text().replace("syntax", " syntax", 1))
    result = run(repo, "--check")
    assert result.returncode == 1
    assert "never edit it" in result.stderr


@pytest.mark.parametrize("name", ["engine_pb2.py", "engine_pb2.pyi", "engine_pb2_grpc.py"])
def test_edited_generated_code_fails(repo: Path, name: str) -> None:
    with (repo / GENERATED / name).open("a") as fh:
        fh.write("# edited\n")
    result = run(repo, "--check")
    assert result.returncode == 1
    assert name in result.stderr


def test_from_takes_the_contract_and_generates(repo: Path, tmp_path: Path) -> None:
    engine = tmp_path / "engine-checkout/engine"
    proto = engine / "proto/ot_engine/v1/engine.proto"
    lib = engine / "crates/ot-engine-proto/src/lib.rs"
    for path in (proto, lib):
        path.parent.mkdir(parents=True)
    proto.write_text('syntax = "proto3";\npackage ot_engine.v1;\nmessage Newer {}\n')
    lib.write_text("pub const CONTRACT_VERSION: (u32, u32) = (1, 99);\n")
    (engine / "Cargo.toml").write_text(
        '[workspace.package]\nversion = "9.8.7"\n\n[workspace.dependencies]\nversion = "0"\n'
    )
    taken = run(repo, "--from", str(engine.parent))
    assert (taken.returncode, taken.stderr) == (0, "")
    recorded = (repo / "engine-contract/VERSION").read_text()
    assert recorded.startswith("engine=9.8.7\ncontract=1.99\nsha256=")
    assert "class Newer" in (repo / GENERATED / "engine_pb2.pyi").read_text()
    assert run(repo, "--check").returncode == 0
