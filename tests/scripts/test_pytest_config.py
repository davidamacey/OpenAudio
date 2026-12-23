"""The backend's pytest settings (used in containers, which see only backend/) match the root ones."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHARED = ("python_files", "addopts", "timeout", "markers")


def pytest_section(path: Path) -> dict[str, object]:
    with path.open("rb") as fh:
        return dict(tomllib.load(fh)["tool"]["pytest"]["ini_options"])


def test_backend_pytest_settings_match_the_root() -> None:
    root = pytest_section(ROOT / "pyproject.toml")
    backend = pytest_section(ROOT / "backend" / "pyproject.toml")
    assert {k: backend.get(k) for k in SHARED} == {k: root.get(k) for k in SHARED}
