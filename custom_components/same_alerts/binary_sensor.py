"""Binary sensors: an active alert per significance, and receiver connectivity."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import signal_receiver, signal_update
from .core.codes import SIG_EMERGENCY, SIG_STATEMENT, SIG_WARNING, SIG_WATCH, effective_significance
from .entity import SameEntity, alert_summary

SIGNIFICANCE_KEYS = {
    SIG_WARNING: "warning_active",
    SIG_WATCH: "watch_active",
    SIG_EMERGENCY: "emergency_active",
    SIG_STATEMENT: "statement_active",
}


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    entities: list[BinarySensorEntity] = [SignificanceActive(entry, sig) for sig in SIGNIFICANCE_KEYS]
    if entry.runtime_data.receiver_specific:
        entities.append(ReceiverOnline(entry))
    async_add_entities(entities)


class SignificanceActive(SameEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.SAFETY

    def __init__(self, entry, significance: str) -> None:
        super().__init__(entry, SIGNIFICANCE_KEYS[significance])
        self._sig = significance

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, signal_update(self._entry.entry_id), self._refresh)
        )
        self._refresh()

    @callback
    def _refresh(self) -> None:
        active = [a for a in self._data.tracker.active(dt_util.utcnow())
                  if effective_significance(a.significance) == self._sig]
        self._attr_is_on = bool(active)
        self._attr_extra_state_attributes = {"alerts": [alert_summary(a) for a in active]}
        if self.hass:
            self.async_write_ha_state()


class ReceiverOnline(SameEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry) -> None:
        super().__init__(entry, "receiver")

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, signal_receiver(self._entry.entry_id), self._refresh)
        )
        self._refresh()

    @callback
    def _refresh(self) -> None:
        avail = self._data.availability
        self._attr_is_on = None if avail is None else avail == "online"
        if self.hass:
            self.async_write_ha_state()
