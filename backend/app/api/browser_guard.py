"""Keep web pages in the user's browser from driving or reading the API.

OpenAudio has no accounts and listens on the LAN, so two browser attacks matter:

- DNS rebinding: a page on `rebind.evil.example` re-points its name at this machine and then talks to
  the API as same-origin, with `Host: rebind.evil.example`. A browser request (one that carries
  `Sec-Fetch-Site` or `Origin`) must name a host an attacker cannot own: an IP address, a bare machine
  name, a name under a suffix that exists only on local networks (`.local`, RFC 6762; `.home.arpa`,
  RFC 8375; `.internal`, reserved by ICANN in 2024; and the router defaults `.lan` and `.home`), or a
  name this install answers to (ALLOWED_HOSTS, PUBLIC_BASE_URL). So the LAN works without a list, and
  only a public domain name has to be listed.
- Cross-site request forgery: a form or `fetch` from another site posts to the API (a multipart upload
  needs no CORS preflight). Unsafe methods from another origin are refused unless that origin is in
  CORS_ALLOW_ORIGINS.

Why custom: Starlette's TrustedHostMiddleware takes a fixed list of names (with `*.` wildcards), so it
cannot allow "any IP literal", and applying it to every request refused Open WebUI through
`host.docker.internal` and LAN-IP use in OpenSpeakers' measurement
(open_speakers docs/design/audit_fixes_plan.md, BE3). Here the Host rule applies to browser requests
only; callers that are not browsers send no `Origin` and cannot be steered by a web page.

The CSRF rule follows Go's net/http CrossOriginProtection
(https://pkg.go.dev/net/http#CrossOriginProtection, src/net/http/csrf.go) and the OWASP CSRF
Prevention Cheat Sheet, "Fetch Metadata headers"
(https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html#fetch-metadata-headers):
GET, HEAD and OPTIONS always pass; `Sec-Fetch-Site: same-origin` or `none` passes; any other value
passes only from a trusted origin. Without `Sec-Fetch-Site` (browsers before 2023) the `Origin` is
compared with `Host`; neither header means not a browser, which passes. `Origin: null` is not evidence
of same-origin (OWASP) and is refused. Unlike Go, the ports are not compared: nginx forwards
`Host: $host`, which has none.
"""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import Settings

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# Compose service names that reach the API: nginx and the Vite dev server proxy to `backend`.
SERVICE_NAMES = ("backend", "frontend")
# Suffixes no public DNS name can have, so no attacker's page can be served under them.
LAN_SUFFIXES = (".localhost", ".local", ".lan", ".home", ".home.arpa", ".internal")


def host_name(value: str) -> str | None:
    """The host of a Host header or URL authority (`name:port`, `[v6]:port`), lower case; None when
    it does not parse."""
    try:
        name = urlsplit(f"//{value.strip()}").hostname
    except ValueError:
        return None
    return name.rstrip(".") if name else None


def _is_ip(name: str) -> bool:
    try:
        ipaddress.ip_address(name)
    except ValueError:
        return False
    return True


def allowed_host_names(settings: Settings) -> frozenset[str]:
    project = settings.compose_project_name.strip().lower()
    names = {*SERVICE_NAMES, *(f"{project}-{suffix}" for suffix in ("backend", "api", "frontend"))}
    for entry in (*settings.allowed_hosts, urlsplit(settings.public_base_url).netloc):
        name = host_name(entry)
        if name:
            names.add(name)
    return frozenset(names)


class BrowserGuard:
    """Refuse a browser request to a host this install does not answer to (400) and an unsafe
    request from another origin (403)."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.hosts = allowed_host_names(settings)
        self.origins = frozenset(settings.cors_allow_origins)

    def host_allowed(self, name: str) -> bool:
        return (
            _is_ip(name)
            or "." not in name  # localhost, a machine name, a compose service
            or name.endswith(LAN_SUFFIXES)
            or name in self.hosts
        )

    def origin_trusted(self, origin: str, host: str) -> bool:
        """An Origin without Sec-Fetch-Site: listed, or naming the host it was sent to."""
        return origin in self.origins or host_name(urlsplit(origin).netloc) == host

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        site = headers.get("sec-fetch-site")
        origin = headers.get("origin")
        host = host_name(headers.get("host", ""))
        if site is None and origin is None:
            await self.app(scope, receive, send)
            return
        if host is None or not self.host_allowed(host):
            shown = host or headers.get("host", "")
            response = JSONResponse(
                {
                    "detail": f"Host {shown} is not allowed; add it to ALLOWED_HOSTS",
                    "code": "host_not_allowed",
                },
                status_code=400,
            )
            await response(scope, receive, send)
            return
        if scope["method"] not in SAFE_METHODS and not self._same_origin(site, origin, host):
            response = JSONResponse(
                {
                    "detail": "a request from another site may not change anything here; "
                    "list its origin in CORS_ALLOW_ORIGINS if it should",
                    "code": "cross_site_request",
                },
                status_code=403,
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)

    def _same_origin(self, site: str | None, origin: str | None, host: str) -> bool:
        if site in ("same-origin", "none"):
            return True
        if site is not None:  # cross-site, same-site or a value from the future
            return origin is not None and origin in self.origins
        return origin is None or self.origin_trusted(origin, host)
