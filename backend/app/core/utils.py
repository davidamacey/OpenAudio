"""
Core Utilities

Shared helper functions used across the application.
"""

import re


def sanitize_filename(name: str) -> str:
    """
    Sanitize a filename for safe use in Content-Disposition headers.

    Strips/replaces characters outside [a-zA-Z0-9._- ] with underscores.

    Args:
        name: The original filename.

    Returns:
        A sanitized filename safe for HTTP headers.
    """
    # Replace any character not in the safe set with underscore
    sanitized = re.sub(r"[^a-zA-Z0-9._\-\s]", "_", name)
    # Collapse multiple underscores
    sanitized = re.sub(r"__+", "_", sanitized)
    # Strip leading/trailing whitespace and underscores
    sanitized = sanitized.strip(" _")
    return sanitized or "download"


def escape_like(s: str) -> str:
    """
    Escape special characters for SQL LIKE patterns.

    Prevents user input containing %, _, or \\ from being interpreted
    as LIKE wildcards.

    Args:
        s: The raw search string.

    Returns:
        The escaped string safe for interpolation into LIKE patterns.
    """
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
