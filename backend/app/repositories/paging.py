"""Keyset (cursor) paging, never OFFSET.

A cursor names the last row of a page by its public id, so no integer key leaves the backend. The
repository reads that row's sort columns (`cursor_row`) and continues after them.

A list sorted by a column a person can edit (annotations and the transcript, by start time) uses a
keyed cursor instead: the public id and the sort value the page ended on. Read again, an edited
row's new value would skip or repeat the rows between its old and new place; the carried value
does not move. The public id still resolves to the row's integer id, the tie-breaker, which never
leaves the backend; a deleted row is refused as before.
"""

from __future__ import annotations

import base64
import math
import struct
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Row, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.core.errors import Invalid
from app.db.base import PublicIdMixin


def _bad_cursor() -> Invalid:
    return Invalid("the cursor is not valid for this list", code="bad_cursor")


def encode_cursor(public_id: UUID) -> str:
    return base64.urlsafe_b64encode(public_id.bytes).decode().rstrip("=")


def _raw(cursor: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
    except ValueError as exc:
        raise _bad_cursor() from exc


def decode_cursor(cursor: str | None) -> UUID | None:
    if not cursor:
        return None
    try:
        return UUID(bytes=_raw(cursor))
    except ValueError as exc:
        raise _bad_cursor() from exc


_SORT = struct.Struct(">d")


def encode_keyed_cursor(public_id: UUID, sort: float) -> str:
    """The public id and the sort value the page ended on (an IEEE double, as stored)."""
    raw = public_id.bytes + _SORT.pack(sort)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_keyed_cursor(cursor: str | None) -> tuple[UUID, float] | None:
    if not cursor:
        return None
    raw = _raw(cursor)
    if len(raw) != 16 + _SORT.size:
        raise _bad_cursor()
    (sort,) = _SORT.unpack(raw[16:])
    if not math.isfinite(sort):
        raise _bad_cursor()
    return UUID(bytes=raw[:16]), sort


def cursor_row(
    db: Session,
    model: type[PublicIdMixin],
    public_id: UUID,
    *sort: InstrumentedAttribute[Any],
) -> Row[*tuple[Any, ...]]:
    """The sort columns of the row a cursor names (uq_<table>_public_id). A row that does not exist
    (any more) is refused: comparing with nothing would end the list early."""
    row = db.execute(select(*sort).where(model.public_id == public_id)).one_or_none()
    if row is None:
        raise _bad_cursor()
    return row


def split_page[T](rows: Sequence[T], limit: int) -> tuple[list[T], bool]:
    """Rows were fetched with limit + 1; return the page and whether more follow."""
    return list(rows[:limit]), len(rows) > limit


def escape_like(text: str) -> str:
    """Escape LIKE wildcards so user input matches literally (used with ESCAPE '\\')."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
