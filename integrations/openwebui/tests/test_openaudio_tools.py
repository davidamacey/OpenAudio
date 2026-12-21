"""The Open WebUI tool against a fake OpenAudio server and stand-ins for the Open WebUI modules."""

from __future__ import annotations

import asyncio
import email
import importlib.util
import json
import sys
import threading
import types
from email.message import Message
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

TOOL_PATH = Path(__file__).resolve().parents[1] / "openaudio_tools.py"
JOB = "3f2b8a10-0000-4000-8000-000000000001"
API_KEY = "key-of-the-fake-server"


def load_tool():
    spec = importlib.util.spec_from_file_location("openaudio_tools", TOOL_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tool_module = load_tool()


class FakeOpenAudio(ThreadingHTTPServer):
    """Records each request; `jobs` is the list of bodies successive status calls answer."""

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.requests: list[tuple[str, str, str | None]] = []
        self.submitted: dict[str, object] = {}
        self.submit_status = 202
        self.submit_body: dict = {"job_id": JOB, "status": "queued", "poll": f"/v1/jobs/{JOB}"}
        self.jobs: list[dict] = []
        self.search_status = 200
        self.search_body: dict = {"items": []}


class Handler(BaseHTTPRequestHandler):
    server: FakeOpenAudio

    def log_message(self, *args: object) -> None:
        pass

    def reply(self, status: int, body: bytes, content_type: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authorised(self) -> bool:
        self.server.requests.append((self.command, self.path, self.headers.get("Authorization")))
        if self.headers.get("Authorization") == f"Bearer {API_KEY}":
            return True
        self.reply(401, b'{"detail": "a valid bearer token is required", "code": "unauthorized"}')
        return False

    def do_GET(self) -> None:
        if not self.authorised():
            return
        if self.path == "/v1/operations":
            operations = [
                {
                    "id": "clean",
                    "summary": "Remove noise.",
                    "params": {"strength": {}},
                    "ready": True,
                },
                {
                    "id": "separate",
                    "summary": "Split.",
                    "params": {},
                    "ready": False,
                    "reason": "no GPU",
                },
            ]
            self.reply(200, json.dumps({"operations": operations}).encode())
        elif self.path == f"/v1/jobs/{JOB}":
            job = self.server.jobs.pop(0) if len(self.server.jobs) > 1 else self.server.jobs[0]
            self.reply(200, json.dumps(job).encode())
        elif self.path.startswith("/v1/search?"):
            body = json.dumps(self.server.search_body).encode()
            self.reply(self.server.search_status, body)
        elif self.path == "/v1/outputs/out-1":
            self.reply(200, b"RIFFcleaned", "audio/wav")
        else:
            self.reply(404, b'{"detail": "not found", "code": "not_found"}')

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if not self.authorised():
            return
        head = f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode()
        message: Message = email.message_from_bytes(head + body)
        for part in message.get_payload():
            name = part.get_param("name", header="content-disposition")
            data = part.get_payload(decode=True)
            self.server.submitted[name] = data if name == "file" else data.decode()
        self.reply(self.server.submit_status, json.dumps(self.server.submit_body).encode())


def job(status: str = "succeeded", **extra) -> dict:
    return {
        "job_id": JOB,
        "operation": "clean",
        "status": status,
        "progress": 1.0 if status == "succeeded" else 0.4,
        "summary": "Removed the noise.",
        "recording": {"id": "r1", "name": "talk", "url": "http://openaudio.test/r/r1"},
        "outputs": [
            {
                "id": "out-1",
                "name": "talk_cleaned.wav",
                "kind": "audio",
                "format": "wav",
                "media_type": "audio/wav",
                "bytes": 11,
                "url": "/v1/outputs/out-1",
            }
        ]
        if status == "succeeded"
        else [],
        "error": "the file is damaged" if status == "failed" else None,
        **extra,
    }


@pytest.fixture
def server():
    fake = FakeOpenAudio()
    thread = threading.Thread(target=fake.serve_forever, daemon=True)
    thread.start()
    yield fake
    fake.shutdown()
    fake.server_close()


class Record:
    def __init__(self, file_id: str, owner: str, path: Path, content_type: str) -> None:
        self.id, self.user_id, self.path = file_id, owner, str(path)
        self.filename = path.name
        self.meta = {"content_type": content_type}


@pytest.fixture
def webui(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Fake open_webui modules; returns what they were asked to store and the file records."""
    state = types.SimpleNamespace(records={}, uploads=[], links=[])

    def add(file_id: str, owner: str = "u1", content_type: str = "audio/wav") -> None:
        path = tmp_path / f"{file_id}.wav"
        path.write_bytes(b"RIFF" + file_id.encode())
        state.records[file_id] = Record(file_id, owner, path, content_type)

    state.add = add

    async def get_file_by_id(file_id: str):
        return state.records.get(file_id)

    async def upload_file_handler(request, file, metadata, process, user):
        content = file.file.read()
        state.uploads.append(
            (file.filename, file.content_type, content, metadata, process, user.id)
        )
        return types.SimpleNamespace(id=f"stored-{len(state.uploads)}")

    async def insert_chat_files(**kwargs):
        state.links.append(kwargs)

    class UserModel(BaseModel):
        id: str
        name: str = ""

    modules = {
        "open_webui.models.files": {"Files": types.SimpleNamespace(get_file_by_id=get_file_by_id)},
        "open_webui.models.chats": {
            "Chats": types.SimpleNamespace(insert_chat_files=insert_chat_files)
        },
        "open_webui.models.users": {"UserModel": UserModel},
        "open_webui.storage.provider": {
            "Storage": types.SimpleNamespace(get_file=lambda path: path)
        },
        "open_webui.routers.files": {"upload_file_handler": upload_file_handler},
        "open_webui.utils.chat_id": {
            "is_saved_chat_id": lambda chat: bool(chat) and not chat.startswith("local:")
        },
    }
    for name, attributes in modules.items():
        module = types.ModuleType(name)
        module.__dict__.update(attributes)
        monkeypatch.setitem(sys.modules, name, module)
    return state


class Emitter:
    def __init__(self) -> None:
        self.statuses: list[dict] = []

    async def __call__(self, event: dict) -> None:
        assert event["type"] == "status"
        self.statuses.append(event["data"])


def make_tool(server: FakeOpenAudio, **valves):
    tool = tool_module.Tools()
    tool.valves.base_url = f"http://127.0.0.1:{server.server_address[1]}"
    tool.valves.api_key = API_KEY
    for key, value in valves.items():
        setattr(tool.valves, key, value)
    return tool


def request():
    def url_path_for(name: str, **params: str) -> str:
        assert name == "get_file_content_by_id"
        return f"/api/v1/files/{params['id']}/content"

    app = types.SimpleNamespace(url_path_for=url_path_for)
    return types.SimpleNamespace(app=app)


def chat(*file_ids: str, chat_id: str = "c1") -> dict:
    return {
        "__files__": [{"type": "file", "id": file_id} for file_id in file_ids],
        "__user__": {"id": "u1", "name": "Sam", "email": "ignored"},
        "__request__": request(),
        "__chat_id__": chat_id,
        "__message_id__": "m1",
    }


def test_lists_operations_with_their_state(server: FakeOpenAudio) -> None:
    text = asyncio.run(make_tool(server).list_audio_operations())

    assert "clean: Remove noise. Options: strength." in text
    assert "(not available: no GPU)" in text


def test_clean_sends_the_file_and_saves_the_result(server: FakeOpenAudio, webui) -> None:
    webui.add("f1")
    server.jobs = [job("running"), job()]
    emitter = Emitter()

    page, answer = asyncio.run(
        make_tool(server).clean_audio(strength=0.5, __event_emitter__=emitter, **chat("f1"))
    )

    assert server.submitted["operation"] == "clean"
    assert json.loads(server.submitted["params"]) == {"strength": 0.5}
    assert server.submitted["file"] == b"RIFFf1"
    assert server.submitted["wait_s"] == "120"
    name, content_type, content, metadata, process, user = webui.uploads[0]
    assert (name, content_type, content, process, user) == (
        "talk_cleaned.wav",
        "audio/wav",
        b"RIFFcleaned",
        False,
        "u1",
    )
    assert metadata["job_id"] == JOB
    assert webui.links == [
        {"chat_id": "c1", "message_id": "m1", "file_ids": ["stored-1"], "user_id": "u1"}
    ]
    assert isinstance(page, HTMLResponse)
    assert b'src="/api/v1/files/stored-1/content"' in page.body
    assert "Removed the noise." in answer and "http://openaudio.test/r/r1" in answer
    assert any("running (40%)" in s["description"] for s in emitter.statuses)
    assert emitter.statuses[-1]["done"] is True


def test_a_temporary_chat_is_not_linked(server: FakeOpenAudio, webui) -> None:
    webui.add("f1")
    server.jobs = [job()]

    asyncio.run(make_tool(server).label_audio(**chat("f1", chat_id="local:x")))

    assert webui.links == []
    assert "chat_id" not in webui.uploads[0][3]


@pytest.mark.parametrize(
    ("call", "operation", "params"),
    [
        (("separate_audio", {"prompt": "a car horn"}), "separate", {"prompt": "a car horn"}),
        (("transcribe_audio", {"language": "de"}), "transcribe", {"language": "de"}),
        (("transcribe_audio", {}), "transcribe", {}),
        (
            ("run_audio_operation", {"operation": "trim", "options": '{"pad_s": 1}'}),
            "trim",
            {"pad_s": 1},
        ),
        (("describe_audio", {}), "describe", {}),
        (
            ("ask_audio", {"question": "How many people speak?"}),
            "ask",
            {"question": "How many people speak?", "engine": "listen"},
        ),
        (
            ("ask_audio", {"question": "Who is angry?", "engine": "read"}),
            "ask",
            {"question": "Who is angry?", "engine": "read"},
        ),
        (("find_clip", {}), "find", {}),
    ],
)
def test_each_method_sends_its_operation(
    server: FakeOpenAudio, webui, call: tuple, operation: str, params: dict
) -> None:
    webui.add("f1")
    server.jobs = [job(outputs=[])]
    method, arguments = call

    answer = asyncio.run(getattr(make_tool(server), method)(**arguments, **chat("f1")))

    assert server.submitted["operation"] == operation
    assert json.loads(server.submitted["params"]) == params
    assert answer.startswith("Removed the noise.")


@pytest.mark.parametrize(
    ("files", "wanted", "expected"),
    [
        ([], "", "Please attach the audio or video file"),
        ([("f1", "u2", "audio/wav")], "", "Please attach"),
        ([("f1", "u2", "audio/wav")], "f1", "Please attach"),
        ([("f1", "u1", "text/plain")], "", "Please attach"),
        (
            [("f1", "u1", "audio/wav"), ("f2", "u1", "video/mp4")],
            "",
            "say which one: f1.wav (id f1)",
        ),
    ],
)
def test_only_the_users_own_attached_recording_is_read(
    server: FakeOpenAudio, webui, files: list, wanted: str, expected: str
) -> None:
    for file_id, owner, content_type in files:
        webui.add(file_id, owner, content_type)

    answer = asyncio.run(make_tool(server).label_audio(wanted, **chat(*[f[0] for f in files])))

    assert expected in answer
    assert server.requests == []


def test_a_file_from_another_chat_is_refused(server: FakeOpenAudio, webui) -> None:
    webui.add("f1")
    webui.add("elsewhere")

    answer = asyncio.run(make_tool(server).clean_audio("elsewhere", **chat("f1")))

    assert answer == "That file is not attached to this chat."
    assert server.requests == []


def test_a_wrong_key_is_one_sentence(server: FakeOpenAudio, webui) -> None:
    webui.add("f1")

    answer = asyncio.run(make_tool(server, api_key="wrong").clean_audio(**chat("f1")))

    assert answer == "OpenAudio refused the API key set in this tool's Valves."
    assert webui.uploads == []


def test_the_servers_reason_is_passed_on(server: FakeOpenAudio, webui) -> None:
    webui.add("f1")
    server.submit_status = 413
    server.submit_body = {"detail": "upload is larger than 2048 MB", "code": "too_large"}

    answer = asyncio.run(make_tool(server).clean_audio(**chat("f1")))

    assert answer == "OpenAudio refused the request: upload is larger than 2048 MB."


def test_a_failed_job_says_why(server: FakeOpenAudio, webui) -> None:
    webui.add("f1")
    server.jobs = [job("failed")]

    answer = asyncio.run(make_tool(server).clean_audio(**chat("f1")))

    assert answer == "OpenAudio could not finish (failed): the file is damaged"


def test_a_long_job_hands_back_its_id_and_status_fetches_it_later(
    server: FakeOpenAudio, webui
) -> None:
    webui.add("f1")
    server.jobs = [job("running")]
    tool = make_tool(server, max_wait_s=0)

    answer = asyncio.run(tool.clean_audio(**chat("f1")))

    assert JOB in answer and "still working" in answer
    assert server.submitted["wait_s"] == "0"
    server.jobs = [job()]
    context = {k: v for k, v in chat().items() if k != "__files__"}
    page, done = asyncio.run(tool.audio_job_status(JOB, **context))
    assert "talk_cleaned.wav" in done
    assert isinstance(page, HTMLResponse)


def test_a_job_id_cannot_steer_the_request(server: FakeOpenAudio) -> None:
    answer = asyncio.run(make_tool(server).audio_job_status("../outputs/out-1"))

    assert answer == "That is not an OpenAudio job id."
    assert server.requests == []


def test_an_unreachable_server_is_one_sentence() -> None:
    tool = tool_module.Tools()
    tool.valves.base_url = "http://127.0.0.1:9"

    answer = asyncio.run(tool.list_audio_operations())

    assert answer == "OpenAudio is not answering right now; please try again in a minute."


def hit(name: str, *ranges: tuple[float, float]) -> dict:
    return {
        "recording": {"id": name, "name": name, "duration_s": 4000.0},
        "score": 0.4,
        "ranges": [{"start_s": start, "end_s": end, "score": 0.4} for start, end in ranges],
        "url": f"http://openaudio.test/r/{name}",
    }


def test_search_lists_each_recording_with_its_times_and_link(server: FakeOpenAudio) -> None:
    server.search_body = {
        "items": [hit("park", (5.0, 15.0), (65.0, 75.5)), hit("street", (3725.0, 3735.0))]
    }

    text = asyncio.run(make_tool(server).search_audio("A dog barks & growls."))

    assert server.requests[0][:2] == ("GET", "/v1/search?q=A+dog+barks+%26+growls.&limit=10")
    assert "park: 0:05-0:15, 1:05-1:15. http://openaudio.test/r/park" in text
    assert "street: 1:02:05-1:02:15. http://openaudio.test/r/street" in text


@pytest.mark.parametrize(("asked", "sent"), [(0, 1), (500, 50)])
def test_search_keeps_the_limit_in_bounds(server: FakeOpenAudio, asked: int, sent: int) -> None:
    asyncio.run(make_tool(server).search_audio("A car horn.", limit=asked))

    assert server.requests[0][1].endswith(f"&limit={sent}")


def test_search_without_a_match_says_so(server: FakeOpenAudio) -> None:
    answer = asyncio.run(make_tool(server).search_audio("A cello plays."))

    assert answer == "No recording in OpenAudio matches that description."


def test_search_passes_on_why_it_is_unavailable(server: FakeOpenAudio) -> None:
    server.search_status = 503
    server.search_body = {"detail": "search is not available now", "code": "query_unavailable"}

    answer = asyncio.run(make_tool(server).search_audio("A cello plays."))

    assert answer == "OpenAudio refused the request: search is not available now."


def test_the_valves_file_names_only_valves() -> None:
    values = json.loads(TOOL_PATH.with_name("openaudio_tools.valves.json").read_text())

    assert set(values) <= set(tool_module.Tools.Valves.model_fields)
