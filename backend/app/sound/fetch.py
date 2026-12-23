"""Download a URL to a file with SSRF checks on every redirect hop (BE H7).

httpx follows no redirect by itself here; each Location is validated (scheme, host resolving only to
public addresses) before it is requested. The request then goes to an address that was checked, not
to the name, so a DNS server that answers differently the second time changes nothing; the `Host`
header and the TLS server name (`sni_hostname`) keep the name
(https://www.python-httpx.org/advanced/extensions/). `trust_env` is off so a proxy variable cannot
route around that. Size and time are bounded: a timeout per read and a deadline for the whole
download (https://docs.python.org/3/library/asyncio-task.html#timeouts).
"""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import logging
import socket
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urljoin

import httpx

log = logging.getLogger(__name__)

MAX_REDIRECTS = 5
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
# The whole download, redirects included: 2 GB at about 5 Mbit/s.
DEADLINE_S = 3600.0


class FetchError(RuntimeError):
    """A URL that cannot or may not be fetched; the message is safe to show."""


Resolver = Callable[[str, int], list[str]]
Progress = Callable[[int], None]


def _resolve(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise FetchError(f"cannot resolve {host}") from exc
    return [str(info[4][0]) for info in infos]


def check_url(url: str, resolve: Resolver = _resolve) -> list[str]:
    """Refuse non-http(s) URLs and hosts that resolve to private, loopback or link-local addresses.
    Returns the checked addresses; a request must go to one of them."""
    try:
        parsed = httpx.URL(url)
    except httpx.InvalidURL as exc:
        raise FetchError(f"not a usable URL: {exc}") from exc
    if parsed.scheme not in ("http", "https") or not parsed.host:
        raise FetchError("only http and https URLs with a host are allowed")
    host = parsed.raw_host.decode("ascii")
    addresses = resolve(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    if not addresses:
        raise FetchError(f"{host} has no address")
    for addr in addresses:
        ip = ipaddress.ip_address(addr.split("%")[0])
        if not ip.is_global or ip.is_multicast:
            raise FetchError(f"{host} resolves to a non-public address")
    return list(dict.fromkeys(addresses))


def _client(transport: httpx.AsyncBaseTransport | None) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=TIMEOUT,
        follow_redirects=False,
        trust_env=False,
        # No reuse: a connection verified for one name must not carry another at the same address.
        limits=httpx.Limits(max_keepalive_connections=0),
        transport=transport,
    )


async def _get(client: httpx.AsyncClient, url: httpx.URL, addresses: list[str]) -> httpx.Response:
    """GET `url` under its own name from the first checked address that connects."""

    async def at(address: str) -> httpx.Response:
        request = client.build_request(
            "GET",
            url.copy_with(host=address),
            headers={"Host": url.netloc.decode("ascii")},
            extensions={"sni_hostname": url.raw_host.decode("ascii")},
        )
        return await client.send(request, stream=True)

    *first, last = addresses
    for address in first:
        try:
            return await at(address)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            log.info("%s did not answer at %s, trying the next address: %s", url.host, address, exc)
    return await at(last)


async def _save(
    resp: httpx.Response, dest: Path, max_bytes: int, on_progress: Progress | None
) -> tuple[str, int]:
    if resp.status_code != 200:
        raise FetchError(f"the server answered {resp.status_code}")
    declared = resp.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        raise FetchError("the file is larger than the upload limit")
    digest = hashlib.sha256()
    size = 0
    with dest.open("wb") as out:
        # No chunk size: each network read is handled as it comes.
        async for chunk in resp.aiter_bytes():
            size += len(chunk)
            if size > max_bytes:
                raise FetchError("the file is larger than the upload limit")
            digest.update(chunk)
            out.write(chunk)
            if on_progress is not None:
                on_progress(size)
    return digest.hexdigest(), size


async def _follow(
    client: httpx.AsyncClient,
    url: str,
    dest: Path,
    max_bytes: int,
    resolve: Resolver,
    on_progress: Progress | None,
) -> tuple[str, str, int]:
    current, host = url, None
    for _ in range(MAX_REDIRECTS + 1):
        addresses = check_url(current, resolve)
        target = httpx.URL(current)
        if target.host != host:
            client.cookies.clear()  # stored by address, so another name there would receive them
            host = target.host
        resp = await _get(client, target, addresses)
        try:
            if not resp.is_redirect:
                sha256, size = await _save(resp, dest, max_bytes, on_progress)
                return current, sha256, size
            location = resp.headers.get("location")
            if not location:
                raise FetchError("redirect without a Location header")
            current = urljoin(current, location)
        finally:
            await resp.aclose()
    raise FetchError(f"more than {MAX_REDIRECTS} redirects")


def download(
    url: str,
    dest: Path,
    max_bytes: int,
    *,
    resolve: Resolver = _resolve,
    transport: httpx.AsyncBaseTransport | None = None,
    on_progress: Progress | None = None,
) -> tuple[str, str, int]:
    """Fetch url into dest. Returns (final_url, sha256, size). For workers: it runs its own event
    loop, so that one deadline covers connecting, headers and body."""

    async def bounded() -> tuple[str, str, int]:
        async with asyncio.timeout(DEADLINE_S), _client(transport) as client:
            return await _follow(client, url, dest, max_bytes, resolve, on_progress)

    try:
        return asyncio.run(bounded())
    except TimeoutError as exc:
        raise FetchError(f"the download took longer than {DEADLINE_S:g} s") from exc
    except httpx.HTTPError as exc:
        raise FetchError(f"download failed: {exc}") from exc
