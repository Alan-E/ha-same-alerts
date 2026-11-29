"""Clip proxy: serves an alert's audio through Home Assistant.

The receiver's clip_url is usually only reachable on the home network. This
view fetches the clip from the receiver and serves it at
/api/same_alerts/clip/<entry_id>/<alert key>.mp3?token=<token>, so it plays
wherever the Home Assistant app or browser can reach Home Assistant.

The token is an HMAC of the entry and alert key with a per-entry secret kept
in the entry's storage, so links survive restarts and only alerts this entry
knows about can be fetched.
"""
from __future__ import annotations

import logging
from collections import OrderedDict
from http import HTTPStatus

import aiohttp
from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN
from .core.clipauth import CLIP_FILENAME_RE, RangeNotSatisfiable, parse_range, token_valid

_LOGGER = logging.getLogger(__name__)

MAX_CLIP_BYTES = 10 * 1024 * 1024
FETCH_TIMEOUT = aiohttp.ClientTimeout(total=20)
CACHE_ITEMS = 8


class ClipCache:
    """Small in-memory cache so range requests don't refetch from the receiver."""

    def __init__(self) -> None:
        self._items: OrderedDict[str, bytes] = OrderedDict()

    def get(self, key: str) -> bytes | None:
        body = self._items.get(key)
        if body is not None:
            self._items.move_to_end(key)
        return body

    def put(self, key: str, body: bytes) -> None:
        self._items[key] = body
        self._items.move_to_end(key)
        while len(self._items) > CACHE_ITEMS:
            self._items.popitem(last=False)


async def _fetch(hass: HomeAssistant, url: str) -> bytes | None:
    if not url.lower().startswith(("http://", "https://")):
        return None
    session = async_get_clientsession(hass)
    try:
        async with session.get(url, timeout=FETCH_TIMEOUT, allow_redirects=False) as resp:
            if resp.status != HTTPStatus.OK:
                _LOGGER.warning("Clip fetch %s returned HTTP %s", url, resp.status)
                return None
            ctype = resp.headers.get("Content-Type", "")
            if not ctype.lower().startswith("audio/"):
                _LOGGER.warning("Clip fetch %s returned %r, not audio", url, ctype)
                return None
            body = bytearray()
            async for chunk in resp.content.iter_chunked(65536):
                body += chunk
                if len(body) > MAX_CLIP_BYTES:
                    _LOGGER.warning("Clip %s is larger than %d bytes", url, MAX_CLIP_BYTES)
                    return None
            return bytes(body)
    except (aiohttp.ClientError, TimeoutError) as exc:
        _LOGGER.warning("Clip fetch %s failed: %s", url, exc)
        return None


class SameClipView(HomeAssistantView):
    url = "/api/same_alerts/clip/{entry_id}/{filename}"
    name = "api:same_alerts:clip"
    requires_auth = False  # the link token is the authorization

    async def get(self, request: web.Request, entry_id: str, filename: str) -> web.StreamResponse:
        hass: HomeAssistant = request.app["hass"]
        m = CLIP_FILENAME_RE.match(filename)
        entry = hass.config_entries.async_get_entry(entry_id)
        if (
            not m
            or entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
        ):
            return web.Response(status=HTTPStatus.NOT_FOUND)
        key = m[1]
        data = entry.runtime_data
        if not token_valid(data.clip_secret, entry_id, key, request.query.get("token")):
            return web.Response(status=HTTPStatus.NOT_FOUND)
        alert = data.tracker.alerts.get(key)
        if alert is None or not alert.clip_url:
            return web.Response(status=HTTPStatus.NOT_FOUND)

        body = data.clip_cache.get(key)
        if body is None:
            body = await _fetch(hass, alert.clip_url)
            if body is None:
                return web.Response(status=HTTPStatus.BAD_GATEWAY)
            data.clip_cache.put(key, body)

        headers = {
            "Accept-Ranges": "bytes",
            "Cache-Control": "private, max-age=3600",
            "Content-Disposition": f'inline; filename="{key}.mp3"',
        }
        size = len(body)
        try:
            rng = parse_range(request.headers.get("Range"), size)
        except RangeNotSatisfiable:
            headers["Content-Range"] = f"bytes */{size}"
            return web.Response(status=HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, headers=headers)
        if rng is None:
            return web.Response(body=body, content_type="audio/mpeg", headers=headers)
        start, end = rng
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        return web.Response(
            status=HTTPStatus.PARTIAL_CONTENT, body=body[start:end + 1],
            content_type="audio/mpeg", headers=headers,
        )
