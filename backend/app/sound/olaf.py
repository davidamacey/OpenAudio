"""The Olaf acoustic fingerprinting CLI (v4.1.2, https://github.com/JorenSix/Olaf, docs/source/cli.md
and configuration.md).

`olaf store --with-ids --format json FILE ID` indexes a file under our id (the recording's public
id); `olaf query --fragmented --format json FILE` prints one JSON object per 30 s query fragment. Olaf
decodes audio itself (libav is linked in). Its config is `~/.olaf/olaf_config.json` when present,
else `olaf_config.json` beside the binary, whose `db_folder` the image points under FINGERPRINT_DIR.
Every call here writes a copy of that config, sized for a library (FINGERPRINT_MAX_RESULTS), under a
private HOME; a rebuild also gives it another `db_folder`, indexes into the fresh folder and then
swaps it in.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.analysis.matches import parse

QUERY_TIMEOUT_S = 1800  # a 4 h recording, fragment by fragment
STORE_TIMEOUT_S = 3600
# Matches Olaf returns per query (per 30 s fragment with --fragmented); its own default is 50
# (targets/cli/olaf_cli_config.zig). Each stored recording takes one per time offset, and a deleted one
# keeps its own until a rebuild, so a library with many copies of one file needs far more.
FINGERPRINT_MAX_RESULTS = 500


class OlafError(RuntimeError):
    """Olaf is missing or failed; the message is safe to show."""


def binary() -> Path:
    found = shutil.which("olaf")
    if found is None:
        raise OlafError("the olaf binary is not installed in this image")
    return Path(found)


def image_config() -> dict[str, Any]:
    """The config beside the binary (the image's settings)."""
    path = binary().parent / "olaf_config.json"
    try:
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise OlafError(f"cannot read {path}: {exc}") from exc
    return data


class Olaf:
    def __init__(self, home: Path) -> None:
        """`home`: a private HOME whose `.olaf/olaf_config.json` overrides the image's config."""
        self.home = home

    @classmethod
    def for_library(cls, home: Path, db_folder: Path | None = None) -> Olaf:
        """An Olaf with the image's config, sized for a library, written under `home`; it reads
        and writes the index in `db_folder` when given (rebuilds), else the image's."""
        config = image_config()
        config["max_results"] = FINGERPRINT_MAX_RESULTS
        if db_folder is not None:
            db_folder.mkdir(parents=True, exist_ok=True)
            config["db_folder"] = f"{db_folder}/"
        (home / ".olaf").mkdir(parents=True, exist_ok=True)
        (home / ".olaf" / "olaf_config.json").write_text(json.dumps(config), encoding="utf-8")
        return cls(home)

    def _run(self, args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        env = {**os.environ, "HOME": str(self.home)}
        try:
            proc = subprocess.run(
                [str(binary()), *args],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            raise OlafError(f"olaf {args[0]} took longer than {timeout:.0f} s") from exc
        if proc.returncode != 0:
            lines = [ln for ln in proc.stderr.splitlines() if ln.strip()]
            raise OlafError(f"olaf {args[0]} failed: {lines[-1] if lines else proc.returncode}")
        return proc

    def store(self, audio: Path, ident: str) -> None:
        """Index `audio` under `ident`; an id already in the index is skipped by Olaf."""
        self._run(["store", "--with-ids", "--format", "json", str(audio), ident], STORE_TIMEOUT_S)

    def query(self, audio: Path) -> list[dict[str, Any]]:
        proc = self._run(["query", "--fragmented", "--format", "json", str(audio)], QUERY_TIMEOUT_S)
        try:
            return parse(proc.stdout)
        except ValueError as exc:
            raise OlafError(f"olaf printed output that is not JSON: {exc}") from exc
