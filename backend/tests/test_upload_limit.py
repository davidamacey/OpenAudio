"""An upload body is cut off at MAX_UPLOAD_MB while it is being received, with or without a
Content-Length (hardening item 7)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from app.api.app import create_app
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.storage.local import LocalStorage, get_storage

MB = 1024 * 1024
CHUNK = 64 * 1024
OFFERED = 24 * MB
BOUNDARY = "limit-test"
HEAD = (
    f"--{BOUNDARY}\r\n"
    'Content-Disposition: form-data; name="file"; filename="a.wav"\r\n'
    "Content-Type: audio/wav\r\n\r\n"
).encode()


def _post(tmp_path: Path, headers: list[tuple[bytes, bytes]]) -> tuple[int, Any, int]:
    """Drive the ASGI app with a 24 MB multipart upload against a 1 MB limit. Returns the status,
    the JSON body and how many body bytes the app took from `receive`."""
    settings = Settings.model_validate(
        {
            "postgres_password": "p1",
            "redis_password": "r1",
            "max_upload_mb": 1,
            "scratch_dir": str(tmp_path / "scratch"),
        }
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_storage] = lambda: LocalStorage(tmp_path / "media")
    read = 0
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        nonlocal read
        body = HEAD if read == 0 else b"\0" * CHUNK
        read += len(body)
        more = read < OFFERED
        if not more:
            body += f"\r\n--{BOUNDARY}--\r\n".encode()
        return {"type": "http.request", "body": body, "more_body": more}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/v1/recordings",
        "raw_path": b"/api/v1/recordings",
        "root_path": "",
        "query_string": b"",
        "headers": [
            (b"content-type", f"multipart/form-data; boundary={BOUNDARY}".encode()),
            *headers,
        ],
        "client": ("127.0.0.1", 1),
        "server": ("test", 80),
    }
    asyncio.run(app(scope, receive, send))
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return status, json.loads(body), read


def test_a_body_without_a_length_is_cut_off_at_the_limit(tmp_path: Path) -> None:
    status, body, read = _post(tmp_path, [(b"transfer-encoding", b"chunked")])
    # The limit, its 1 MB multipart envelope allowance and at most one chunk over.
    assert read <= 2 * MB + CHUNK
    assert status == 413
    assert body == {"detail": "the upload is larger than MAX_UPLOAD_MB", "code": "too_large"}


def test_a_declared_length_over_the_limit_is_refused_before_anything_is_read(
    tmp_path: Path,
) -> None:
    status, body, read = _post(tmp_path, [(b"content-length", str(OFFERED).encode())])
    assert (status, body["code"], read) == (413, "too_large", 0)
