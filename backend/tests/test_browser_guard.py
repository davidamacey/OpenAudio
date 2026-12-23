"""A web page in the user's browser cannot drive or read the API: DNS rebinding (a foreign Host from a
browser) is 400, a cross-site write is 403, a /v1/jobs body that is neither JSON nor multipart is 415.
Callers that are not browsers (Open WebUI, curl, healthchecks) send no Origin and pass untouched."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.api.app import create_app
from app.core.config import Settings, get_settings
from app.db.session import get_db

UI = "http://localhost:5473"
UPLOAD = {"file": ("a.wav", b"RIFF", "audio/wav")}


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "postgres_password": "p1",
        "redis_password": "r1",
        "public_base_url": "http://audio.example.org:5473",
        "allowed_hosts": "my-server,my-server.lan",
    }
    values.update(overrides)
    return Settings.model_validate(values)


@pytest.fixture
def client() -> Iterator[TestClient]:
    settings = make_settings()
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    # No database: a request that gets past the guard fails at its route, never with 400/403/415.
    app.dependency_overrides[get_db] = lambda: None
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def browser(site: str, origin: str | None, host: str = "localhost:5473") -> dict[str, str]:
    headers = {"Host": host, "Sec-Fetch-Site": site}
    if origin is not None:
        headers["Origin"] = origin
    return headers


# --- The three proofs --------------------------------------------------------------------------


def test_rebinding_host_from_a_browser_is_400(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/recordings",
        headers=browser("same-origin", None, host="rebind.evil.example:5473"),
    )
    assert resp.status_code == 400
    assert resp.json() == {
        "detail": "Host rebind.evil.example is not allowed; add it to ALLOWED_HOSTS",
        "code": "host_not_allowed",
    }


def test_cross_site_multipart_upload_is_403(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/recordings", files=UPLOAD, headers=browser("cross-site", "http://evil.example")
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == "cross_site_request"


def test_text_plain_tool_job_is_415(client: TestClient) -> None:
    resp = client.post(
        "/v1/jobs",
        content=b'{"operation": "clean", "source_url": "http://x.test/a.wav"}',
        headers={"Content-Type": "text/plain"},
    )
    assert resp.status_code == 415
    assert resp.json()["code"] == "unsupported_media_type"


# --- More refusals --------------------------------------------------------------------------------


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_every_unsafe_method_is_refused_cross_site(client: TestClient, method: str) -> None:
    resp = client.request(
        method.upper(),
        "/api/v1/recordings/8d6c6a0e-6f0e-4c8b-9f0e-000000000001",
        headers=browser("cross-site", "http://evil.example"),
    )
    assert resp.status_code == 403


def test_same_site_from_an_unlisted_origin_is_403(client: TestClient) -> None:
    # Another port of the same machine is the same site; only CORS_ALLOW_ORIGINS may write.
    resp = client.post(
        "/api/v1/recordings", files=UPLOAD, headers=browser("same-site", "http://localhost:9999")
    )
    assert resp.status_code == 403


def test_old_browser_with_a_foreign_origin_is_403(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/recordings",
        files=UPLOAD,
        headers={"Origin": "http://evil.example", "Host": "localhost:5473"},
    )
    assert resp.status_code == 403


def test_null_origin_is_not_same_origin(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/recordings", files=UPLOAD, headers={"Origin": "null", "Host": "localhost:5473"}
    )
    assert resp.status_code == 403


def test_tool_job_without_a_content_type_is_415(client: TestClient) -> None:
    resp = client.post("/v1/jobs", content=b'{"operation": "clean"}')
    assert resp.status_code == 415


# --- Controls: legitimate callers pass the guard ----------------------------------------------


def passed(resp: Response) -> bool:
    """The request reached its route (which, with no database, may still fail)."""
    if resp.status_code not in (400, 403, 415):
        return True
    return resp.json().get("code") == "bad_params"


@pytest.mark.parametrize(
    "host",
    ["backend:8080", "openaudio-api:8080", "openaudio-backend:8080", "host.docker.internal:5474"],
)
def test_open_webui_without_origin_passes(client: TestClient, host: str) -> None:
    resp = client.post("/v1/jobs", json={"operation": "clean"}, headers={"Host": host})
    assert resp.status_code == 400 and resp.json()["code"] == "bad_params"  # reached the route


def test_curl_without_origin_passes(client: TestClient) -> None:
    resp = client.get("/v1/operations", headers={"Host": "anything.example:5474"})
    assert resp.status_code == 200


@pytest.mark.parametrize(
    "host",
    [
        "192.168.1.20:5473",
        "[fe80::1]:5473",
        "localhost:5473",
        "ui.localhost:5473",
        "my-server",  # nginx forwards $host, which has no port
        "my-server.lan:5473",
        "audio.example.org",  # the host of PUBLIC_BASE_URL
        "backend:8080",  # the Vite dev server forwards Host: backend
    ],
)
def test_browser_on_an_allowed_host_passes(client: TestClient, host: str) -> None:
    resp = client.get("/v1/operations", headers=browser("same-origin", None, host=host))
    assert resp.status_code == 200


@pytest.fixture
def unlisted() -> Iterator[TestClient]:
    """An install with nothing in ALLOWED_HOSTS: only the LAN rules decide."""
    settings = make_settings(allowed_hosts="")
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize(
    "host",
    [
        "my-server",  # a bare machine name: no public site has one
        "my-server.local:5473",  # mDNS, RFC 6762
        "nas.lan:5473",
        "media.home",
        "box.home.arpa",  # RFC 8375
        "box.internal",  # reserved for private use by ICANN (2024)
    ],
)
def test_lan_names_pass_without_being_listed(unlisted: TestClient, host: str) -> None:
    resp = unlisted.get("/v1/operations", headers=browser("same-origin", None, host=host))
    assert resp.status_code == 200


@pytest.mark.parametrize(
    "host", ["my-server.example.com", "box.tailnet-1234.ts.net:5473", "local.evil.example"]
)
def test_a_public_domain_name_not_in_allowed_hosts_is_400(unlisted: TestClient, host: str) -> None:
    resp = unlisted.get("/v1/operations", headers=browser("same-origin", None, host=host))
    assert resp.status_code == 400
    assert "ALLOWED_HOSTS" in resp.json()["detail"]


def test_same_origin_browser_post_passes(client: TestClient) -> None:
    resp = client.post(
        "/v1/jobs",
        json={"operation": "clean"},
        headers=browser("same-origin", "http://my-server:5473", host="my-server"),
    )
    assert passed(resp)


def test_listed_origin_may_write_cross_site(client: TestClient) -> None:
    resp = client.post(
        "/v1/jobs",
        json={"operation": "clean"},
        headers=browser("same-site", "http://localhost:5173"),
    )
    assert passed(resp)


def test_old_browser_same_host_origin_passes(client: TestClient) -> None:
    # nginx's $host drops the port, so only the host names are compared.
    resp = client.post(
        "/v1/jobs",
        json={"operation": "clean"},
        headers={"Origin": "http://my-server:5473", "Host": "my-server"},
    )
    assert passed(resp)


def test_cross_site_read_is_not_refused(client: TestClient) -> None:
    # CORS keeps the answer from the page; a GET changes nothing.
    resp = client.get("/v1/operations", headers=browser("cross-site", "http://evil.example"))
    assert resp.status_code == 200


def test_json_subtypes_and_multipart_reach_the_tool_route(client: TestClient) -> None:
    for content_type in (
        "application/json",
        "application/json; charset=utf-8",
        "application/x+json",
    ):
        resp = client.post(
            "/v1/jobs", content=b'{"operation": "clean"}', headers={"Content-Type": content_type}
        )
        assert resp.status_code == 400 and resp.json()["code"] == "bad_params", content_type
    resp = client.post("/v1/jobs", data={"operation": "clean"}, files=UPLOAD)
    assert passed(resp)
