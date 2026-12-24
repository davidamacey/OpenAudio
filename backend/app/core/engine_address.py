"""The address of an audio engine, as a setting gives it. Without gRPC, so every process can check its settings
with it."""

from __future__ import annotations

from typing import Final
from urllib.parse import urlsplit

GRPC_PORT: Final = 8711


def host_port(url: str) -> str:
    """`host:port` of an address such as `http://ot-engine:8711`, the engine's gRPC listener. ValueError, in
    words for the operator, for anything else."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port or GRPC_PORT
    except ValueError:
        host, port = None, GRPC_PORT
    if host is None or parts.scheme != "http" or parts.path.strip("/") or "@" in parts.netloc:
        raise ValueError("the engine address must look like http://ot-engine:8711")
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
