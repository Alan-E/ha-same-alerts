"""Event entity: fires for each new alert, update, and clip that passes the filters."""
from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import EVENT_TYPE_CLIP, EVENT_TYPE_NEW, EVENT_TYPE_UPDATE, signal_alert
from .core.alerts import CLIP, NEW, UPDATE, Result
from .entity import SameEntity, headline

KIND_TO_EVENT = {NEW: EVENT_TYPE_NEW, UPDATE: EVENT_TYPE_UPDATE, CLIP: EVENT_TYPE_CLIP}


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([SameAlertEvent(entry)])


class SameAlertEvent(SameEntity, EventEntity):
    _attr_event_types = [EVENT_TYPE_NEW, EVENT_TYPE_UPDATE, EVENT_TYPE_CLIP]

    def __init__(self, entry) -> None:
        super().__init__(entry, "alert")

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, signal_alert(self._entry.entry_id), self._handle)
        )

    @callback
    def _handle(self, result: Result) -> None:
        event_type = KIND_TO_EVENT.get(result.kind)
        if event_type is None or result.alert is None:
            return
        alert = result.alert
        attrs = alert.as_dict()
        attrs["notify"] = result.notify
        attrs["clip_proxy_url"] = self._data.clip_proxy_url(alert)
        attrs["headline"] = headline(alert, result.kind == UPDATE or bool(alert.updates))
        if result.updated_alert is not None:
            attrs["updated_headline"] = headline(result.updated_alert)
        self._trigger_event(event_type, attrs)
        self.async_write_ha_state()
