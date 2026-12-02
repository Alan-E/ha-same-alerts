"""Shared entity base and alert formatting."""
from __future__ import annotations

import datetime as dt

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.util import dt as dt_util

from .const import CONF_RECEIVER_ID, CONF_TOPIC_PREFIX, DOMAIN
from .core.alerts import Alert
from .core.codes import SIGNIFICANCE_NAMES
from .core.same import location_names


class SameEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry, key: str) -> None:
        self._entry = entry
        self._data = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="SAME / NOAA Weather Radio",
            model=f"MQTT {entry.data[CONF_TOPIC_PREFIX]}/{entry.data[CONF_RECEIVER_ID]}",
            entry_type=DeviceEntryType.SERVICE,
        )


def local_time(iso: str, now: dt.datetime | None = None) -> str:
    """'4:45 PM' today, '11:02 AM tomorrow', or 'Fri 8:00 PM' further out (local time)."""
    t = dt_util.as_local(dt.datetime.fromisoformat(iso))
    clock = t.strftime("%I:%M %p").lstrip("0")
    days = (t.date() - dt_util.as_local(now or dt_util.utcnow()).date()).days
    if days == 1:
        return f"{clock} tomorrow"
    if days > 1:
        return f"{t.strftime('%a')} {clock}"
    return clock


def headline(alert: Alert, is_update: bool = False) -> str:
    until = local_time(alert.expires)
    if is_update:
        return f"{alert.event} updated — now until {until}"
    return f"{alert.event} until {until}"


def alert_summary(alert: Alert, clip_proxy_url: str | None = None) -> dict:
    """Compact form for sensor attributes."""
    return {
        "event": alert.event,
        "event_code": alert.event_code,
        "significance": SIGNIFICANCE_NAMES.get(alert.significance, "Unknown"),
        "headline": headline(alert, bool(alert.updates)),
        "issued": alert.issued,
        "expires": alert.expires,
        "locations": alert.active_locations,
        "location_names": location_names(alert.active_locations),
        "clip_url": alert.clip_url,
        "clip_proxy_url": clip_proxy_url,
        "header": alert.header,
    }
