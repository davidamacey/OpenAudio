"""URL import: private addresses and redirects to them are refused (plan 6: URL import)."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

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
        if request.url.host == "public.test":
            return httpx.Response(302, headers={"location": "http://inside.test/secret"})
        return httpx.Response(200, content=b"secret")

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    table = {"public.test": PUBLIC, "inside.test": "10.1.2.3"}
    with pytest.raises(FetchError, match="non-public"):
        download(
            "http://public.test/a.mp3",
            tmp_path / "out",
            1000,
            resolve=resolver(table),
            client=client,
        )
    assert not (tmp_path / "out").exists()


def test_download_follows_public_redirects_and_hashes(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/start":
            return httpx.Response(301, headers={"location": "/file.wav"})
        return httpx.Response(200, content=b"abc")

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    final, sha, size = download(
        "http://public.test/start",
        tmp_path / "out",
        1000,
        resolve=resolver({"public.test": PUBLIC}),
        client=client,
    )
    assert final == "http://public.test/file.wav"
    assert sha == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert size == 3


def test_download_stops_at_the_size_limit(tmp_path: Path) -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, content=b"x" * 50))
    )
    with pytest.raises(FetchError, match="larger than"):
        download(
            "http://public.test/a",
            tmp_path / "o",
            10,
            resolve=resolver({"public.test": PUBLIC}),
            client=client,
        )
