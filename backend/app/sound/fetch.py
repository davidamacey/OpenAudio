"""Download a URL to a file with SSRF checks on every redirect hop (BE H7).

httpx follows no redirect by itself here; each Location is validated (scheme, host resolving only to
public addresses) before it is requested. Size and time are bounded.
"""

from __future__ import annotations

import hashlib
import ipaddress
import socket
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx

MAX_REDIRECTS = 5
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
CHUNK = 1 << 20


class FetchError(RuntimeError):
    """A URL that cannot or may not be fetched; the message is safe to show."""


Resolver = Callable[[str, int], list[str]]


def _resolve(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise FetchError(f"cannot resolve {host}") from exc
    return [str(info[4][0]) for info in infos]


def check_url(url: str, resolve: Resolver = _resolve) -> None:
    """Refuse non-http(s) URLs and hosts that resolve to private, loopback or link-local addresses."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise FetchError("only http and https URLs with a host are allowed")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    addresses = resolve(parsed.hostname, port)
    if not addresses:
        raise FetchError(f"{parsed.hostname} has no address")
    for addr in addresses:
        ip = ipaddress.ip_address(addr.split("%")[0])
        if not ip.is_global or ip.is_multicast:
            raise FetchError(f"{parsed.hostname} resolves to a non-public address")


def download(
    url: str,
    dest: Path,
    max_bytes: int,
    *,
    resolve: Resolver = _resolve,
    client: httpx.Client | None = None,
    on_progress: Callable[[int], None] | None = None,
) -> tuple[str, str, int]:
    """Fetch url into dest. Returns (final_url, sha256, size)."""
    own = client is None
    http = client or httpx.Client(timeout=TIMEOUT, follow_redirects=False)
    try:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            check_url(current, resolve)
            with http.stream("GET", current) as resp:
                if resp.is_redirect:
                    location = resp.headers.get("location")
                    if not location:
                        raise FetchError("redirect without a Location header")
                    current = urljoin(current, location)
                    continue
                if resp.status_code != 200:
                    raise FetchError(f"the server answered {resp.status_code}")
                declared = resp.headers.get("content-length")
                if declared and declared.isdigit() and int(declared) > max_bytes:
                    raise FetchError("the file is larger than the upload limit")
                digest = hashlib.sha256()
                size = 0
                with dest.open("wb") as out:
                    for chunk in resp.iter_bytes(CHUNK):
                        size += len(chunk)
                        if size > max_bytes:
                            raise FetchError("the file is larger than the upload limit")
                        digest.update(chunk)
                        out.write(chunk)
                        if on_progress is not None:
                            on_progress(size)
                return current, digest.hexdigest(), size
        raise FetchError(f"more than {MAX_REDIRECTS} redirects")
    except httpx.HTTPError as exc:
        raise FetchError(f"download failed: {exc}") from exc
    finally:
        if own:
            http.close()
