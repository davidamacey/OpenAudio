"""Transcription through OpenTranscribe, the stack's transcription service (TRANSCRIPTION_PROVIDER).

Client of OpenTranscribe's public API (transcribe-app `backend/app`, read at HEAD 5f1a697f):
* auth: `Authorization: Bearer otst_...` service token with media:submit, media:read, media:delete
  (`api/endpoints/auth/dependencies.py`);
* `POST /api/files` multipart `file` (audio/*), transcription starts on upload; the file id is the
  `X-File-ID` response header (`api/endpoints/files/__init__.py`);
* `GET /api/files/{uuid}?segment_limit=1`: `status` ends as completed, error, cancelled or orphaned,
  with `user_message`/`error_reason` (`schemas/media.py`, `core/enums.py`);
* `GET /api/files/{uuid}/segments?include=words&segment_limit=2000&segment_cursor=`: pages of
  `transcript_segments` with `start_time`, `end_time`, `text`, `speaker_label` and `words` as
  `[start_s, end_s, char_start, char_end, score]` tuples into `text` (`schemas/transcript.py`,
  `services/transcripts/segment_words.py`); an empty page with `redaction_pending` is retried;
* `DELETE /api/files/{uuid}` then `DELETE /api/files/{uuid}/purge` (`cancel_upload.py`, `trash.py`).
  The first cancels a running task (`trash_service._after_trash`), so a cancelled job stops the remote
  work too; `POST /api/files/{uuid}/cancel` takes a signed-in session, not a service token.
Every wait calls `AudioInput.check` at least each POLL_S, which raises when the job is cancelled.
Rate limits answer 429 with Retry-After, honoured here. The upload takes no language option: the
service's account setting decides it.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.runtime import AudioInput, Segment, Transcript, Word

log = logging.getLogger(__name__)

KEY = "opentranscribe"
DONE = "completed"
FAILED = frozenset({"error", "cancelled", "orphaned"})
POLL_S = 5.0
PAGE = 2000
REQUEST_TIMEOUT = httpx.Timeout(60.0, connect=10.0)
UPLOAD_TIMEOUT = httpx.Timeout(600.0, connect=10.0)


class OpenTranscribeError(RuntimeError):
    """OpenTranscribe refused or failed the transcription; the message is shown on the job."""


def words_of(segment: dict[str, Any]) -> list[Word]:
    text = str(segment.get("text") or "")
    out: list[Word] = []
    for item in segment.get("words") or []:
        start, end, c0, c1 = item[0], item[1], item[2], item[3]
        score = item[4] if len(item) > 4 else None
        token = text[int(c0) : int(c1)].strip()
        if token and float(end) > float(start):
            out.append(
                Word(
                    start_s=float(start),
                    end_s=float(end),
                    word=token,
                    confidence=float(score) if score is not None else None,
                )
            )
    return out


def to_segments(raw: list[dict[str, Any]]) -> list[Segment]:
    segments = []
    for seg in raw:
        start, end = float(seg["start_time"]), float(seg["end_time"])
        if end <= start:
            continue
        segments.append(
            Segment(
                start_s=start,
                end_s=end,
                text=str(seg.get("text") or "").strip(),
                words=words_of(seg),
            )
        )
    return segments


class OpenTranscribeClient:
    key = KEY
    task = ModelTask.transcription
    licence = "service"
    vram_gb = 0.0
    sample_rate = 16000

    def __init__(
        self,
        settings: Settings,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.base = settings.opentranscribe_url.rstrip("/")
        self.token = settings.opentranscribe_api_token
        self.deadline_s = settings.opentranscribe_timeout_s
        self._client = client
        self._sleep = sleep

    @property
    def revision(self) -> str:
        return self.base or "unconfigured"

    def load(self) -> None:
        if not self.base or not self.token:
            raise OpenTranscribeError("OPENTRANSCRIBE_URL and OPENTRANSCRIBE_API_TOKEN are not set")

    def unload(self) -> None:
        return None

    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base,
                timeout=REQUEST_TIMEOUT,
                headers={"Authorization": f"Bearer {self.token}"},
            )
        return self._client

    def _pause(self, seconds: float, check: Callable[[], None]) -> None:
        """Sleep, calling `check` after at most POLL_S at a time."""
        while seconds > 0:
            self._sleep(min(seconds, POLL_S))
            seconds -= POLL_S
            check()

    def _call(
        self, method: str, url: str, *, check: Callable[[], None] = lambda: None, **kwargs: Any
    ) -> httpx.Response:
        for _ in range(5):
            try:
                resp = self._http().request(method, url, **kwargs)
            except httpx.HTTPError as exc:
                raise OpenTranscribeError(f"OpenTranscribe is unreachable: {exc}") from exc
            if resp.status_code != 429:
                return resp
            self._pause(float(resp.headers.get("Retry-After", "5")), check)
        raise OpenTranscribeError("OpenTranscribe kept answering 429 (rate limit)")

    @staticmethod
    def _detail(resp: httpx.Response) -> str:
        try:
            body = resp.json()
            return str(body.get("detail") or body.get("message") or body)
        except ValueError:
            return resp.text[:300]

    def submit(self, path: Path, check: Callable[[], None]) -> str:
        with path.open("rb") as fh:
            resp = self._call(
                "POST",
                "/api/files",
                files={"file": (path.name, fh, "audio/flac")},
                headers={"X-Skip-Summary": "true"},
                timeout=UPLOAD_TIMEOUT,
                check=check,
            )
        if resp.status_code not in (200, 201, 202):
            raise OpenTranscribeError(
                f"OpenTranscribe refused the upload ({resp.status_code}): {self._detail(resp)}"
            )
        file_id = resp.headers.get("X-File-ID") or resp.json().get("uuid")
        if not file_id:
            raise OpenTranscribeError("OpenTranscribe returned no file id")
        return str(file_id)

    def wait(self, file_id: str, check: Callable[[], None]) -> None:
        started = time.monotonic()
        while True:
            resp = self._call(
                "GET", f"/api/files/{file_id}", params={"segment_limit": 1}, check=check
            )
            if resp.status_code != 200:
                raise OpenTranscribeError(
                    f"status check failed ({resp.status_code}): {self._detail(resp)}"
                )
            body = resp.json()
            status = str(body.get("status"))
            if status == DONE:
                return
            if status in FAILED:
                reason = body.get("user_message") or body.get("error_reason") or status
                raise OpenTranscribeError(f"OpenTranscribe {status}: {reason}")
            if time.monotonic() - started > self.deadline_s:
                raise OpenTranscribeError(
                    "OpenTranscribe did not finish in OPENTRANSCRIBE_TIMEOUT_S"
                )
            self._pause(POLL_S, check)

    def segments(self, file_id: str, check: Callable[[], None]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        cursor: str | None = None
        for _attempt in range(60):
            params: dict[str, Any] = {"include": "words", "segment_limit": PAGE}
            if cursor:
                params["segment_cursor"] = cursor
            resp = self._call("GET", f"/api/files/{file_id}/segments", params=params, check=check)
            if resp.status_code != 200:
                raise OpenTranscribeError(
                    f"could not read the transcript ({resp.status_code}): {self._detail(resp)}"
                )
            page = resp.json()
            if page.get("redaction_pending") and not page.get("transcript_segments"):
                self._pause(POLL_S, check)
                continue
            out.extend(page.get("transcript_segments") or [])
            cursor = page.get("next_segment_cursor")
            if not cursor:
                return out
        raise OpenTranscribeError("the transcript stayed unavailable (redaction pending)")

    def delete(self, file_id: str) -> None:
        for path in (f"/api/files/{file_id}", f"/api/files/{file_id}/purge"):
            try:
                self._call("DELETE", path)
            except OpenTranscribeError:
                log.warning("could not delete %s from OpenTranscribe", file_id)
                return

    def transcribe(self, item: AudioInput) -> Transcript:
        self.load()
        file_id = self.submit(item.path, item.check)
        try:
            self.wait(file_id, item.check)
            segments = to_segments(self.segments(file_id, item.check))
        finally:
            self.delete(file_id)
        return Transcript(language=item.language, segments=segments, model_key=KEY)
