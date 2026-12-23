"""URL import: private addresses and redirects to them are refused (plan 6: URL import)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path

import httpx
import pytest

from app.sound import fetch
from app.sound.fetch import FetchError, Resolver, check_url, download

PUBLIC = "93.184.216.34"


def resolver(table: dict[str, str]) -> Resolver:
    return lambda host, _port: [table[host]]


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "10.0.0.5", "192.168.1.2", "169.254.169.254", "::1", "fd00::1", "100.64.0.1"],
)
def test_private_addresses_are_refused(address: str) -> None:
    with pytest.raises(FetchError, match="non-public"):
        check_url("http://example.test/a.mp3", resolver({"example.test": address}))


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.test/a", "http:///nohost"])
def test_only_http_with_a_host(url: str) -> None:
    with pytest.raises(FetchError, match="only http"):
        check_url(url, resolver({}))


def test_a_redirect_to_a_private_address_is_refused(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers["host"] == "public.test":
            return httpx.Response(302, headers={"location": "http://inside.test/secret"})
        return httpx.Response(200, content=b"secret")

    table = {"public.test": PUBLIC, "inside.test": "10.1.2.3"}
    with pytest.raises(FetchError, match="non-public"):
        download(
            "http://public.test/a.mp3",
            tmp_path / "out",
            1000,
            resolve=resolver(table),
            transport=httpx.MockTransport(handler),
        )
    assert not (tmp_path / "out").exists()


def test_download_follows_public_redirects_and_hashes(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/start":
            return httpx.Response(301, headers={"location": "/file.wav"})
        return httpx.Response(200, content=b"abc")

    final, sha, size = download(
        "http://public.test/start",
        tmp_path / "out",
        1000,
        resolve=resolver({"public.test": PUBLIC}),
        transport=httpx.MockTransport(handler),
    )
    assert final == "http://public.test/file.wav"
    assert sha == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert size == 3


def test_download_stops_at_the_size_limit(tmp_path: Path) -> None:
    with pytest.raises(FetchError, match="larger than"):
        download(
            "http://public.test/a",
            tmp_path / "o",
            10,
            resolve=resolver({"public.test": PUBLIC}),
            transport=httpx.MockTransport(lambda _r: httpx.Response(200, content=b"x" * 50)),
        )


Handler = Callable[[httpx.Request], httpx.Response]


def _serve(
    monkeypatch: pytest.MonkeyPatch, handler: Handler
) -> list[tuple[httpx.BaseTransport | httpx.AsyncBaseTransport, httpx.Request]]:
    """Answer the requests of the client `download` builds for itself; returns (transport, request)
    for each."""
    seen: list[tuple[httpx.BaseTransport | httpx.AsyncBaseTransport, httpx.Request]] = []

    def handle(transport: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        seen.append((transport, request))
        return handler(request)

    async def ahandle(
        transport: httpx.AsyncHTTPTransport, request: httpx.Request
    ) -> httpx.Response:
        seen.append((transport, request))
        return handler(request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", ahandle)
    return seen


def _answers(*addresses: str) -> tuple[Resolver, list[str]]:
    """A resolver giving the next address on each lookup, as a rebinding DNS server does."""
    asked: list[str] = []

    def resolve(host: str, _port: int) -> list[str]:
        asked.append(host)
        return [addresses[min(len(asked), len(addresses)) - 1]]

    return resolve, asked


def test_the_connection_goes_to_the_address_that_was_checked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen = _serve(monkeypatch, lambda _r: httpx.Response(200, content=b"abc"))
    resolve, asked = _answers(PUBLIC, "127.0.0.1")
    final, _, size = download(
        "https://rebind.test:8443/a.wav", tmp_path / "out", 1000, resolve=resolve
    )
    request = seen[0][1]
    assert request.url.host == PUBLIC and request.url.port == 8443
    assert request.headers["host"] == "rebind.test:8443"
    assert request.extensions["sni_hostname"] == "rebind.test"
    assert asked == ["rebind.test"]
    assert (final, size) == ("https://rebind.test:8443/a.wav", 3)


def test_a_host_that_turns_private_on_the_next_hop_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen = _serve(monkeypatch, lambda _r: httpx.Response(302, headers={"location": "/next"}))
    resolve, _ = _answers(PUBLIC, "127.0.0.1")
    with pytest.raises(FetchError, match="non-public"):
        download("http://rebind.test/a", tmp_path / "out", 1000, resolve=resolve)
    assert [r.url.host for _, r in seen] == [PUBLIC]


def test_a_proxy_variable_does_not_route_around_the_pin(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://proxy.test:3128")
    seen = _serve(monkeypatch, lambda _r: httpx.Response(200, content=b"abc"))
    download("http://public.test/a", tmp_path / "o", 10, resolve=resolver({"public.test": PUBLIC}))
    pool = vars(seen[0][0])["_pool"]
    assert type(pool).__name__ in ("ConnectionPool", "AsyncConnectionPool")


def test_the_next_checked_address_is_tried_when_one_does_not_connect(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "2606:4700::1":
            raise httpx.ConnectError("network unreachable", request=request)
        return httpx.Response(200, content=b"abc")

    seen = _serve(monkeypatch, handler)
    download(
        "http://dual.test/a",
        tmp_path / "o",
        10,
        resolve=lambda _h, _p: ["2606:4700::1", PUBLIC],
    )
    assert [r.url.host for _, r in seen] == ["2606:4700::1", PUBLIC]


def test_a_cookie_is_not_carried_to_another_host_at_the_same_address(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers["host"] == "one.test":
            headers = {"location": "http://two.test/b", "set-cookie": "session=s3; Path=/"}
            return httpx.Response(302, headers=headers)
        return httpx.Response(200, content=b"abc")

    seen = _serve(monkeypatch, handler)
    download("http://one.test/a", tmp_path / "o", 10, resolve=lambda _h, _p: [PUBLIC])
    assert "cookie" not in seen[1][1].headers


class _Trickle(httpx.SyncByteStream, httpx.AsyncByteStream):
    """100 bytes, one every 20 ms: each read is quick, the whole takes 2 s."""

    def __iter__(self) -> Iterator[bytes]:
        for _ in range(100):
            time.sleep(0.02)
            yield b"x"

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for _ in range(100):
            await asyncio.sleep(0.02)
            yield b"x"


def test_a_server_that_trickles_bytes_is_cut_at_the_deadline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(fetch, "DEADLINE_S", 0.3, raising=False)
    _serve(monkeypatch, lambda _r: httpx.Response(200, stream=_Trickle()))
    started = time.monotonic()
    with pytest.raises(FetchError, match="took longer"):
        download(
            "http://public.test/a",
            tmp_path / "o",
            1000,
            resolve=resolver({"public.test": PUBLIC}),
        )
    assert time.monotonic() - started < 1.0
