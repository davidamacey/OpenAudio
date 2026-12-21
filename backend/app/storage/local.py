"""Files on the shared media volume (MEDIA_DIR), the only storage implementation."""

from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path
from typing import BinaryIO

from app.core.config import get_settings


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root) or path == self.root:
            raise ValueError(f"storage key escapes the media root: {key!r}")
        return path

    def put(self, key: str, src_path: Path) -> int:
        dest = self._path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f".{dest.name}.part")
        shutil.move(src_path, tmp)
        os.replace(tmp, dest)
        return dest.stat().st_size

    def open(self, key: str) -> BinaryIO:
        return self._path(key).open("rb")

    def local_path(self, key: str) -> Path:
        return self._path(key)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def delete_prefix(self, prefix: str) -> int:
        target = self._path(prefix.rstrip("/"))
        if target.is_file():
            target.unlink()
            return 1
        if not target.is_dir():
            return 0
        count = sum(1 for p in target.rglob("*") if p.is_file())
        shutil.rmtree(target)
        return count

    def size(self, key: str) -> int:
        return self._path(key).stat().st_size


@lru_cache
def get_storage() -> LocalStorage:
    return LocalStorage(get_settings().media_dir)
