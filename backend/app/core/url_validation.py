"""
URL Validation for SSRF Protection

Validates URLs to prevent Server-Side Request Forgery attacks by blocking
requests to internal/private IP ranges and non-HTTP schemes.
"""

import ipaddress
import logging
import socket
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# Hostnames that should always be blocked
_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "169.254.169.254",
    }
)


def _is_private_ip(ip_str: str) -> bool:
    """Check if an IP address is in a private/reserved range."""
    try:
        addr = ipaddress.ip_address(ip_str)
        return (
            addr.is_private
            or addr.is_loopback
            or addr.is_link_local
            or addr.is_reserved
            or addr.is_multicast
        )
    except ValueError:
        return True  # If we can't parse it, block it


def validate_url(url: str) -> str:
    """
    Validate a URL for safe external requests (SSRF protection).

    Allows only http:// and https:// schemes. Resolves the hostname
    and blocks private/internal IP ranges.

    Args:
        url: The URL to validate.

    Returns:
        The validated URL.

    Raises:
        ValueError: If the URL is unsafe or invalid.
    """
    try:
        parsed = urlparse(url)
    except Exception:
        raise ValueError(f"Invalid URL: {url}")

    # Check scheme
    if parsed.scheme not in ("http", "https"):
        raise ValueError(
            f"URL scheme '{parsed.scheme}' is not allowed. Only http and https are permitted."
        )

    # Check hostname exists
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL must include a hostname.")

    # Check against blocked hostnames
    if hostname.lower() in _BLOCKED_HOSTNAMES:
        raise ValueError(f"Requests to '{hostname}' are not allowed.")

    # Resolve hostname and check all resulting IPs
    try:
        addr_infos = socket.getaddrinfo(hostname, parsed.port or 80, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ValueError(f"Could not resolve hostname: {hostname}")

    if not addr_infos:
        raise ValueError(f"No addresses found for hostname: {hostname}")

    for _family, _type, _proto, _canonname, sockaddr in addr_infos:
        ip_str = sockaddr[0]
        if _is_private_ip(ip_str):
            raise ValueError(
                f"URL resolves to a private/internal IP address ({ip_str}). Request blocked."
            )

    return url
