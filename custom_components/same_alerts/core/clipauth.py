"""Clip proxy helpers: link tokens and HTTP byte ranges. No Home Assistant imports."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets

KEY_RE = re.compile(r"^[0-9a-f]{40}$")
CLIP_FILENAME_RE = re.compile(r"^([0-9a-f]{40})\.mp3$")        # legacy: <key>.mp3?token=
TOKEN_FILENAME_RE = re.compile(r"^([0-9a-f]{32})\.mp3$")       # <key>/<token>.mp3
TOKEN_HEX_LEN = 32


def new_secret() -> str:
    return secrets.token_hex(32)


def clip_token(secret: str, entry_id: str, key: str) -> str:
    """Token for one alert's clip link. Stable for as long as the secret is kept."""
    msg = f"{entry_id}/{key}".encode()
    return hmac.new(bytes.fromhex(secret), msg, hashlib.sha256).hexdigest()[:TOKEN_HEX_LEN]


def token_valid(secret: str, entry_id: str, key: str, token: str | None) -> bool:
    if not isinstance(token, str) or len(token) != TOKEN_HEX_LEN:
        return False
    return hmac.compare_digest(clip_token(secret, entry_id, key), token)


def clip_path(entry_id: str, key: str, token: str) -> str:
    """Token in the path, not the query: the iOS Companion app encodes '?' into the
    path when it downloads a relative attachment URL, so a query token is lost."""
    return f"/api/same_alerts/clip/{entry_id}/{key}/{token}.mp3"


class RangeNotSatisfiable(ValueError):
    pass


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """Parse a single 'bytes=' range. Returns (start, end) inclusive, or None for the whole body.

    Multiple ranges and malformed headers are ignored (whole body), as RFC 9110 allows.
    Raises RangeNotSatisfiable when the range starts past the end.
    """
    if not header:
        return None
    m = re.fullmatch(r"\s*bytes=(\d*)-(\d*)\s*", header)
    if not m or (m[1] == "" and m[2] == ""):
        return None
    if m[1] == "":  # suffix: last N bytes
        n = int(m[2])
        if n == 0:
            raise RangeNotSatisfiable(header)
        return (max(size - n, 0), size - 1)
    start = int(m[1])
    end = int(m[2]) if m[2] else size - 1
    if start >= size:
        raise RangeNotSatisfiable(header)
    if end < start:
        return None
    return (start, min(end, size - 1))
