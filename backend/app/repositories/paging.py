"""Keyset (cursor) paging: an opaque token of the last row's sort key, never OFFSET."""

from __future__ import annotations

import base64
import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any, TypeVar

from app.core.errors import Invalid

T = TypeVar("T")


def encode_cursor(*values: Any) -> str:
    plain = [v.isoformat() if isinstance(v, datetime) else v for v in values]
    return base64.urlsafe_b64encode(json.dumps(plain).encode()).decode().rstrip("=")


def decode_cursor(cursor: str | None, kinds: Sequence[type]) -> list[Any] | None:
    """Decode a cursor into values of the given types (datetime, float, int, str)."""
    if not cursor:
        return None
    try:
        raw = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if not isinstance(raw, list) or len(raw) != len(kinds):
            raise ValueError("wrong shape")
        return [
            datetime.fromisoformat(v) if kind is datetime else kind(v)
            for v, kind in zip(raw, kinds, strict=True)
        ]
    except (ValueError, TypeError) as exc:
        raise Invalid("the cursor is not valid for this list", code="bad_cursor") from exc


def split_page[T](rows: Sequence[T], limit: int) -> tuple[list[T], bool]:
    """Rows were fetched with limit + 1; return the page and whether more follow."""
    return list(rows[:limit]), len(rows) > limit


def escape_like(text: str) -> str:
    """Escape LIKE wildcards so user input matches literally (used with ESCAPE '\\')."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
