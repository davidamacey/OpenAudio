"""
title: OpenAudio
description: Clean, separate, transcribe, label, describe, question and search audio or video recordings.
version: 0.3.0
"""

# An Open WebUI workspace tool (https://docs.openwebui.com/features/extensibility/plugin/tools/). It runs inside
# Open WebUI, so it may import only what Open WebUI ships: httpx, pydantic, FastAPI and open_webui itself.

import asyncio
import html
import json
import tempfile
import time
from pathlib import Path

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field

FINISHED = ("succeeded", "failed", "cancelled")
# The longest wait_s one request may ask for (OpenAudio's TOOL_MAX_WAIT_S default); longer jobs are polled.
SUBMIT_WAIT_S = 120
FIRST_POLL_S = 1.0
MAX_POLL_S = 10.0


class _ToolError(Exception):
    """A problem to tell the user, in one sentence."""


def _clock(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


class Tools:
    class Valves(BaseModel):
        base_url: str = Field(
            "http://openaudio-api:8080",
            description="OpenAudio API as Open WebUI reaches it",
        )
        api_key: str = Field("", description="OpenAudio API_TOKEN (empty when the server has none)")
        timeout_s: int = Field(60, description="Seconds to wait for one request")
        max_wait_s: int = Field(
            600, description="Seconds to wait for a job before handing back its id"
        )
        max_file_mb: int = Field(2048, description="Largest attached file sent to OpenAudio")
        max_result_mb: int = Field(512, description="Largest result saved into Open WebUI")

    def __init__(self):
        self.valves = self.Valves()

    async def list_audio_operations(self, __event_emitter__=None) -> str:
        """
        List what OpenAudio can do with a recording right now (clean, separate, transcribe, label and more).
        """
        try:
            body = await self._get_json("/v1/operations")
        except _ToolError as err:
            return await self._done(__event_emitter__, str(err))
        lines = []
        for operation in body.get("operations", []):
            state = "" if operation.get("ready") else f" (not available: {operation.get('reason')})"
            params = ", ".join(operation.get("params") or {}) or "none"
            lines.append(
                f"{operation['id']}: {operation.get('summary', '')} Options: {params}.{state}"
            )
        return "\n".join(lines) or "OpenAudio offers no operations."

    async def clean_audio(
        self,
        file_id: str = "",
        strength: float = 1.0,
        __files__=None,
        __user__=None,
        __request__=None,
        __metadata__=None,
        __chat_id__=None,
        __message_id__=None,
        __event_emitter__=None,
    ):
        """
        Remove noise from the speech in an audio or video file attached to this chat.
        :param file_id: The id of the attached file. Leave empty when the chat has exactly one audio or video file.
        :param strength: How much noise to remove, from 0 (none) to 1 (all of it).
        """
        context = _Context(
            __files__, __user__, __request__, __metadata__, __chat_id__, __message_id__
        )
        return await self._run("clean", file_id, {"strength": strength}, context, __event_emitter__)

    async def separate_audio(
        self,
        prompt: str,
        file_id: str = "",
        __files__=None,
        __user__=None,
        __request__=None,
        __metadata__=None,
        __chat_id__=None,
        __message_id__=None,
        __event_emitter__=None,
    ):
        """
        Take one sound out of an attached recording (for example "a car horn" or "the speaking voice"); returns
        that sound and the rest of the recording.
        :param prompt: The sound to isolate, in English words.
        :param file_id: The id of the attached file. Leave empty when the chat has exactly one audio or video file.
        """
        context = _Context(
            __files__, __user__, __request__, __metadata__, __chat_id__, __message_id__
        )
        return await self._run("separate", file_id, {"prompt": prompt}, context, __event_emitter__)

    async def transcribe_audio(
        self,
        file_id: str = "",
        language: str = "",
        __files__=None,
        __user__=None,
        __request__=None,
        __metadata__=None,
        __chat_id__=None,
        __message_id__=None,
        __event_emitter__=None,
    ):
        """
        Write down what is said in an attached audio or video file, with times.
        :param file_id: The id of the attached file. Leave empty when the chat has exactly one audio or video file.
        :param language: Two-letter language code such as "en" or "de"; leave empty to detect it.
        """
        context = _Context(
            __files__, __user__, __request__, __metadata__, __chat_id__, __message_id__
        )
        options = {"language": language} if language else {}
        return await self._run("transcribe", file_id, options, context, __event_emitter__)

    async def label_audio(
        self,
        file_id: str = "",
        __files__=None,
        __user__=None,
        __request__=None,
        __metadata__=None,
        __chat_id__=None,
        __message_id__=None,
        __event_emitter__=None,
    ):
        """
        Label an attached recording: where speech is, who speaks when, what is said and which sounds occur.
        :param file_id: The id of the attached file. Leave empty when the chat has exactly one audio or video file.
        """
        context = _Context(
            __files__, __user__, __request__, __metadata__, __chat_id__, __message_id__
        )
        return await self._run("label", file_id, {}, context, __event_emitter__)

    async def describe_audio(
        self,
        file_id: str = "",
        __files__=None,
        __user__=None,
        __request__=None,
        __metadata__=None,
        __chat_id__=None,
        __message_id__=None,
        __event_emitter__=None,
    ):
        """
        Describe what is heard in an attached recording: captions of the speech and other sounds, with times.
        :param file_id: The id of the attached file. Leave empty when the chat has exactly one audio or video file.
        """
        context = _Context(
            __files__, __user__, __request__, __metadata__, __chat_id__, __message_id__
        )
        return await self._run("describe", file_id, {}, context, __event_emitter__)

    async def ask_audio(
        self,
        question: str,
        file_id: str = "",
        engine: str = "listen",
        __files__=None,
        __user__=None,
        __request__=None,
        __metadata__=None,
        __chat_id__=None,
        __message_id__=None,
        __event_emitter__=None,
    ):
        """
        Ask a question about an attached recording. The answer comes from an AI model and can be wrong.
        :param question: The question, in words.
        :param file_id: The id of the attached file. Leave empty when the chat has exactly one audio or video file.
        :param engine: "listen" (default) lets an audio model hear the recording. "read" lets a text model answer
            from the analysis (transcript, speakers, events, emotion) without hearing it.
        """
        context = _Context(
            __files__, __user__, __request__, __metadata__, __chat_id__, __message_id__
        )
        return await self._run(
            "ask", file_id, {"question": question, "engine": engine}, context, __event_emitter__
        )

    async def find_clip(
        self,
        file_id: str = "",
        __files__=None,
        __user__=None,
        __request__=None,
        __metadata__=None,
        __chat_id__=None,
        __message_id__=None,
        __event_emitter__=None,
    ):
        """
        Find where the attached clip (at most 60 seconds) occurs in the recordings OpenAudio already holds.
        :param file_id: The id of the attached clip. Leave empty when the chat has exactly one audio or video file.
        """
        context = _Context(
            __files__, __user__, __request__, __metadata__, __chat_id__, __message_id__
        )
        return await self._run("find", file_id, {}, context, __event_emitter__)

    async def search_audio(self, query: str, limit: int = 10, __event_emitter__=None) -> str:
        """
        Search every recording on the OpenAudio server for a sound by describing it; returns recordings with the
        times where it is heard.
        :param query: A short English caption of the sound, such as "A dog barks near traffic."
        :param limit: The most recordings to return, from 1 to 50.
        """
        params = {"q": query, "limit": min(max(limit, 1), 50)}
        try:
            response = await self._request("GET", "/v1/search", params=params)
        except _ToolError as err:
            return await self._done(__event_emitter__, str(err))
        lines = []
        for item in response.json().get("items", []):
            times = ", ".join(
                f"{_clock(r['start_s'])}-{_clock(r['end_s'])}" for r in item["ranges"]
            )
            lines.append(f"{item['recording']['name']}: {times}. {item['url']}")
        answer = "\n".join(lines) or "No recording in OpenAudio matches that description."
        return await self._done(__event_emitter__, answer)

    async def run_audio_operation(
        self,
        operation: str,
        file_id: str = "",
        options: str = "",
        __files__=None,
        __user__=None,
        __request__=None,
        __metadata__=None,
        __chat_id__=None,
        __message_id__=None,
        __event_emitter__=None,
    ):
        """
        Run any other operation that list_audio_operations names (for example trimming silence, splitting at
        pauses or muting parts) on an attached file.
        :param operation: The operation id from list_audio_operations.
        :param file_id: The id of the attached file. Leave empty when the chat has exactly one audio or video file.
        :param options: The operation's options as a JSON object, for example {"start_s": 2}; empty for none.
        """
        try:
            parsed = json.loads(options) if options.strip() else {}
        except json.JSONDecodeError:
            parsed = None
        if not isinstance(parsed, dict):
            return await self._done(__event_emitter__, "The options must be a JSON object.")
        context = _Context(
            __files__, __user__, __request__, __metadata__, __chat_id__, __message_id__
        )
        return await self._run(operation, file_id, parsed, context, __event_emitter__)

    async def audio_job_status(
        self,
        job_id: str,
        __user__=None,
        __request__=None,
        __metadata__=None,
        __chat_id__=None,
        __message_id__=None,
        __event_emitter__=None,
    ):
        """
        Check an OpenAudio job that was still running, and fetch its results when it has finished.
        :param job_id: The job id an earlier OpenAudio answer gave.
        """
        context = _Context([], __user__, __request__, __metadata__, __chat_id__, __message_id__)
        try:
            job = await self._job(job_id)
            if job["status"] not in FINISHED:
                return await self._done(__event_emitter__, self._still_running(job))
            return await self._deliver(job, context, __event_emitter__)
        except _ToolError as err:
            return await self._done(__event_emitter__, str(err))

    async def _run(self, operation, file_id, options, context, emitter):
        try:
            record, path = await self._attached_file(file_id, context)
            await self._status(emitter, f"Sending {record.filename} to OpenAudio.", False)
            job_id = await self._submit(operation, options, record, path)
            job = await self._wait(job_id, operation, emitter)
            if job["status"] not in FINISHED:
                return await self._done(emitter, self._still_running(job))
            return await self._deliver(job, context, emitter)
        except _ToolError as err:
            return await self._done(emitter, str(err))

    async def _attached_file(self, file_id, context):
        """The record and local path of a file this user attached to this chat."""
        from open_webui.models.files import Files
        from open_webui.storage.provider import Storage

        attached = [f.get("id") or (f.get("file") or {}).get("id") for f in context.files]
        if file_id and file_id not in attached:
            raise _ToolError("That file is not attached to this chat.")
        records = []
        for candidate in [file_id] if file_id else attached:
            record = await Files.get_file_by_id(candidate) if candidate else None
            if record is None or record.user_id != context.user.get("id"):
                continue
            kind = (record.meta or {}).get("content_type") or ""
            if file_id or kind.startswith(("audio/", "video/")):
                records.append(record)
        if not records:
            raise _ToolError("Please attach the audio or video file to this chat and try again.")
        if len(records) > 1:
            names = ", ".join(f"{r.filename} (id {r.id})" for r in records)
            raise _ToolError(f"There are several recordings, say which one: {names}.")
        path = Path(await asyncio.to_thread(Storage.get_file, records[0].path))
        if path.stat().st_size > self.valves.max_file_mb * 1024 * 1024:
            raise _ToolError(f"That file is larger than {self.valves.max_file_mb} MB.")
        return records[0], path

    async def _submit(self, operation, options, record, path):
        wait_s = min(self.valves.max_wait_s, SUBMIT_WAIT_S)
        fields = {"operation": operation, "params": json.dumps(options), "wait_s": str(wait_s)}
        content_type = (record.meta or {}).get("content_type") or "application/octet-stream"
        with path.open("rb") as handle:
            response = await self._request(
                "POST",
                "/v1/jobs",
                timeout=wait_s + self.valves.timeout_s,
                data=fields,
                files={"file": (record.filename, handle, content_type)},
            )
        return response.json()["job_id"]

    async def _wait(self, job_id, operation, emitter):
        deadline = time.monotonic() + self.valves.max_wait_s
        delay = FIRST_POLL_S
        while True:
            job = await self._job(job_id)
            if job["status"] in FINISHED or time.monotonic() >= deadline:
                return job
            percent = int(100 * (job.get("progress") or 0))
            await self._status(
                emitter, f"OpenAudio: {operation} {job['status']} ({percent}%).", False
            )
            await asyncio.sleep(min(delay, max(0.0, deadline - time.monotonic())))
            delay = min(delay * 1.5, MAX_POLL_S)

    async def _job(self, job_id):
        if not job_id or any(c not in "0123456789abcdefABCDEF-" for c in job_id):
            raise _ToolError("That is not an OpenAudio job id.")
        return await self._get_json(f"/v1/jobs/{job_id}")

    async def _deliver(self, job, context, emitter):
        """Save the results as Open WebUI files and show them with players and links."""
        if job["status"] != "succeeded":
            reason = job.get("error") or "no reason was given"
            raise _ToolError(f"OpenAudio could not finish ({job['status']}): {reason}")
        recording = job.get("recording") or {}
        parts, saved, skipped = [], [], []
        for output in job.get("outputs", []):
            if output.get("bytes", 0) > self.valves.max_result_mb * 1024 * 1024:
                skipped.append(output["name"])
                continue
            await self._status(emitter, f"Saving {output['name']}.", False)
            url = await self._save(output, job, context)
            saved.append(output["name"])
            name = html.escape(output["name"])
            link = f'<a href="{html.escape(url)}" download="{name}">{name}</a>'
            if output.get("kind") == "audio":
                parts.append(
                    f'<p>{link}<br><audio controls style="width:100%" src="{html.escape(url)}"></audio></p>'
                )
            else:
                parts.append(f"<p>{link}</p>")

        summary = job.get("summary") or "OpenAudio finished."
        sentences = [summary]
        if saved:
            sentences.append(f"Saved in this chat: {', '.join(saved)}.")
        if skipped:
            sentences.append(
                f"Too large to copy here, open them in OpenAudio: {', '.join(skipped)}."
            )
        if recording.get("url"):
            sentences.append(f"Open it in OpenAudio: {recording['url']}")
        answer = " ".join(sentences)
        await self._status(emitter, "OpenAudio is done.", True)
        if not parts:
            return answer
        from fastapi.responses import HTMLResponse

        opened = ""
        if recording.get("url"):
            opened = f'<p><a href="{html.escape(recording["url"])}" target="_blank">Open in OpenAudio</a></p>'
        page = (
            '<div style="font-family:system-ui;font-size:0.9em">'
            f"<p>{html.escape(summary)}</p>{''.join(parts)}{opened}</div>"
            "<script>const r=()=>parent.postMessage({type:'iframe:height',"
            "height:document.documentElement.scrollHeight},'*');addEventListener('load',r);</script>"
        )
        return HTMLResponse(content=page, headers={"Content-Disposition": "inline"}), answer

    async def _save(self, output, job, context):
        """Copy one output into Open WebUI through its own upload, linked to the chat message."""
        from fastapi import UploadFile
        from open_webui.models.chats import Chats
        from open_webui.models.users import UserModel
        from open_webui.routers.files import upload_file_handler
        from open_webui.utils.chat_id import is_saved_chat_id
        from starlette.datastructures import Headers

        fields = UserModel.model_fields
        user = UserModel(**{k: v for k, v in context.user.items() if k in fields})
        metadata = {"kind": output.get("kind"), "source": "openaudio", "job_id": job["job_id"]}
        linked = context.message_id and is_saved_chat_id(context.chat_id)
        if linked:
            metadata.update({"chat_id": context.chat_id, "message_id": context.message_id})

        limit = self.valves.max_result_mb * 1024 * 1024
        with tempfile.SpooledTemporaryFile(max_size=16 * 1024 * 1024) as buffer:
            size = await self._download(f"/v1/outputs/{output['id']}", buffer, limit)
            buffer.seek(0)
            upload = UploadFile(
                file=buffer,
                size=size,
                filename=output["name"],
                headers=Headers(
                    {"content-type": output.get("media_type") or "application/octet-stream"}
                ),
            )
            try:
                item = await upload_file_handler(
                    context.request, file=upload, metadata=metadata, process=False, user=user
                )
                if linked:
                    await Chats.insert_chat_files(
                        chat_id=context.chat_id,
                        message_id=context.message_id,
                        file_ids=[item.id],
                        user_id=user.id,
                    )
            except (OSError, ValueError, HTTPException):
                raise _ToolError(
                    f"I got {output['name']} from OpenAudio but could not save it here."
                ) from None
        return context.request.app.url_path_for("get_file_content_by_id", id=item.id)

    def _client(self, timeout):
        headers = {}
        if self.valves.api_key:
            headers["Authorization"] = f"Bearer {self.valves.api_key}"
        # trust_env off: the API is on the local network and must not go through a proxy.
        return httpx.AsyncClient(
            base_url=self.valves.base_url.rstrip("/"),
            headers=headers,
            timeout=timeout,
            trust_env=False,
        )

    async def _request(self, method, path, timeout=None, **kwargs):
        try:
            async with self._client(timeout or self.valves.timeout_s) as client:
                response = await client.request(method, path, **kwargs)
        except httpx.HTTPError:
            raise _ToolError(
                "OpenAudio is not answering right now; please try again in a minute."
            ) from None
        self._check(response)
        return response

    async def _get_json(self, path):
        return (await self._request("GET", path)).json()

    async def _download(self, path, handle, limit):
        size = 0
        try:
            async with (
                self._client(self.valves.timeout_s) as client,
                client.stream("GET", path) as response,
            ):
                if response.is_error:
                    await response.aread()
                self._check(response)
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    if size > limit:
                        raise _ToolError("A result is larger than this tool is allowed to copy.")
                    handle.write(chunk)
        except httpx.HTTPError:
            raise _ToolError("OpenAudio stopped answering while I fetched the result.") from None
        return size

    @staticmethod
    def _check(response):
        if response.status_code < 400:
            return
        if response.status_code == 401:
            raise _ToolError("OpenAudio refused the API key set in this tool's Valves.")
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        detail = detail if isinstance(detail, str) else f"error {response.status_code}"
        raise _ToolError(f"OpenAudio refused the request: {detail.rstrip('.')}.")

    @staticmethod
    def _still_running(job):
        url = (job.get("recording") or {}).get("url")
        link = f" You can also follow it at {url}" if url else ""
        return f"OpenAudio is still working on it (job id {job['job_id']}). Ask me to check it in a while.{link}"

    async def _status(self, emitter, text, done):
        if emitter:
            await emitter({"type": "status", "data": {"description": text, "done": done}})

    async def _done(self, emitter, text):
        await self._status(emitter, text, True)
        return text


class _Context:
    """What Open WebUI passed about the chat."""

    def __init__(self, files, user, request, metadata, chat_id, message_id):
        metadata = metadata or {}
        self.files = files or []
        self.user = user or {}
        self.request = request
        self.chat_id = chat_id or metadata.get("chat_id")
        self.message_id = message_id or metadata.get("message_id")
