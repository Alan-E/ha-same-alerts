"""Sensors: active alert count, receiver audio level and last header."""
from __future__ import annotations

import datetime as dt

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import signal_receiver, signal_update
from .core.codes import SIGNIFICANCE_NAMES, effective_significance
from .entity import SameEntity, alert_summary


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    entities: list[SensorEntity] = [ActiveAlertsSensor(entry)]
    if entry.runtime_data.receiver_specific:
        entities += [AudioLevelSensor(entry), LastHeaderSensor(entry)]
    async_add_entities(entities)


class ActiveAlertsSensor(SameEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry) -> None:
        super().__init__(entry, "active_alerts")

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, signal_update(self._entry.entry_id), self._refresh)
        )
        self._refresh()

    @callback
    def _refresh(self) -> None:
        active = self._data.tracker.active(dt_util.utcnow())
        self._attr_native_value = len(active)
        highest = effective_significance(active[0].significance) if active else None
        self._attr_extra_state_attributes = {
            "highest_significance": SIGNIFICANCE_NAMES.get(highest) if highest is not None else None,
            "alerts": [alert_summary(a, self._data.clip_proxy_url(a)) for a in active],
        }
        if self.hass:
            self.async_write_ha_state()


class _ReceiverSensor(SameEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, signal_receiver(self._entry.entry_id), self._refresh)
        )
        self._refresh()

    @callback
    def _refresh(self) -> None:
        self._update_from(self._data.status)
        if self.hass:
            self.async_write_ha_state()

    def _update_from(self, status: dict) -> None:
        raise NotImplementedError


class AudioLevelSensor(_ReceiverSensor):
    _attr_native_unit_of_measurement = "dBFS"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(self, entry) -> None:
        super().__init__(entry, "audio_level")

    def _update_from(self, status: dict) -> None:
        level = status.get("audio_level_dbfs")
        self._attr_native_value = level if isinstance(level, (int, float)) else None
        clip = status.get("audio_clipping_pct")
        self._attr_extra_state_attributes = {
            "clipping_pct": clip if isinstance(clip, (int, float)) else None,
            "frequency_mhz": status.get("frequency_mhz"),
            "gain": status.get("gain"),
            "pipeline_restarts": status.get("pipeline_restarts"),
            "pipeline_stalls": status.get("pipeline_stalls"),
            "last_audio_at": status.get("last_audio_at"),
            "receiver_version": status.get("version"),
            "status_updated": status.get("updated"),
        }


class LastHeaderSensor(_ReceiverSensor):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, entry) -> None:
        super().__init__(entry, "last_header")

    def _update_from(self, status: dict) -> None:
        value = status.get("last_header_at")
        parsed = None
        if isinstance(value, str):
            try:
                parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                parsed = None
        self._attr_native_value = parsed if parsed and parsed.tzinfo else None
        self._attr_extra_state_attributes = {"header": status.get("last_header")}
