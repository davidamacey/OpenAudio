"""Rebuild the Olaf fingerprint index from the library's originals, then swap it in.

Usage (in the CPU worker container, which owns the index): `python -m app.cli.fingerprints rebuild`.
Deleting a recording never touches the index (Olaf's delete needs the audio, which is gone); its id
is dropped at query time instead. A rebuild indexes every ready original into a fresh folder beside
the live one, then renames the fresh folder into place, so queries keep working throughout. Index
writers wait on the advisory lock for the whole rebuild.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path

from app.core.config import get_settings
from app.db.session import get_direct_engine, session_scope
from app.repositories import matches as matches_repo
from app.repositories import recordings as rec_repo
from app.sound import olaf
from app.storage.local import get_storage

PAGE = 200


def live_folder() -> Path:
    """The index folder the image's Olaf config names."""
    return Path(str(olaf.image_config()["db_folder"])).expanduser().resolve()


def swap(fresh: Path, live: Path) -> Path | None:
    """Move `fresh` into `live`'s place; the old folder is returned for removal."""
    old = None
    if live.exists():
        old = live.with_name(f"{live.name}.old-{int(time.time())}")
        live.rename(old)
    fresh.rename(live)
    return old


def rebuild() -> int:
    settings = get_settings()
    store = get_storage()
    live = live_folder()
    settings.fingerprint_dir.mkdir(parents=True, exist_ok=True)
    fresh = live.with_name(f"{live.name}.rebuild-{int(time.time())}")
    count = 0
    with (
        tempfile.TemporaryDirectory(dir=settings.scratch_dir, prefix="olaf-home-") as home,
        matches_repo.lock_index(get_direct_engine()),
    ):
        index = olaf.Olaf.for_library(Path(home), fresh)
        after = 0
        while True:
            # One short session per page: none is open while Olaf runs.
            with session_scope() as db:
                page = rec_repo.ready_page(db, after_id=after, limit=PAGE, originals_only=True)
            if not page:
                break
            for rec in page:
                if rec.canonical_key is not None:
                    index.store(store.local_path(rec.canonical_key), str(rec.public_id))
                    count += 1
            after = page[-1].id
            sys.stdout.write(f"indexed {count} recordings\n")
        old = swap(fresh, live)
    if old is not None:
        shutil.rmtree(old, ignore_errors=True)
    sys.stdout.write(f"rebuilt the index with {count} recordings in {live}\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["rebuild"])
    parser.parse_args(argv)
    return rebuild()


if __name__ == "__main__":
    sys.exit(main())
