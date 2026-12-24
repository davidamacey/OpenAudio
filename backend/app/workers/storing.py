"""Results that are files and rows together: the files are in the store before the transaction with their
rows, and go again when that is rolled back, so no row is ever without its file."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.repositories import analysis as repo
from app.storage import base as keys
from app.storage.base import remove_files
from app.workers.context import JobContext, NewChild

log = logging.getLogger(__name__)


@dataclass
class Files:
    """Storage keys: of what this work has put down, and of what has no row once it is committed."""

    new_files: list[str] = field(default_factory=list)
    unused: list[str] = field(default_factory=list)


def stored_before(ctx: JobContext) -> bool:
    """Whether an earlier try wrote the results and its worker died before it could say so. The engine is
    not asked again: it may be gone, and they are there."""
    with ctx.session() as db:
        job = ctx.lock_running(db)
        if not repo.job_has_runs(db, ctx.job_id):
            return False
        ctx.summary, ctx.result = job.summary, job.result
    return True


@contextmanager
def files_with_rows(
    ctx: JobContext, files: Files
) -> Iterator[Callable[[], AbstractContextManager[Session]]]:
    """`with files_with_rows(ctx, files) as transaction`: put the files in the store and name them in
    `files.new_files`, then write their rows in the one `with transaction() as db`. A commit whose answer
    was lost is asked for afterwards."""
    transaction: str | None = None

    @contextmanager
    def rows() -> Iterator[Session]:
        nonlocal transaction
        with ctx.session() as db:
            transaction = repo.transaction_id(db)
            yield db

    try:
        yield rows
    except BaseException as exc:
        committed = _was_committed(ctx, transaction)
        if committed is False:
            remove_files(ctx.store, files.new_files)
        if not (committed and isinstance(exc, SQLAlchemyError)):
            raise
        log.warning("job %s: the results are stored, the commit's answer was lost", ctx.public_id)
    remove_files(ctx.store, files.unused)


def store_child(ctx: JobContext, child: NewChild, files: Files) -> None:
    """Move the files of a recording to be into the store (`JobContext.add_child_recording`)."""
    files.new_files.append(keys.recording_prefix(child.public_id))
    ctx.store.put(keys.canonical_key(child.public_id), child.flac)
    ctx.store.put(keys.peaks_key(child.public_id), child.peaks)


def _was_committed(ctx: JobContext, transaction: str | None) -> bool | None:
    """Whether the transaction is in the database: a connection lost during the commit leaves that open.
    None when it cannot be told; the files then stay, because a file without a row costs space and a row
    without its file costs the result."""
    if transaction is None:
        return False
    try:
        with ctx.session() as db:
            return repo.was_committed(db, transaction)
    except SQLAlchemyError:
        log.exception("job %s: whether its results are stored is unknown", ctx.public_id)
        return None
