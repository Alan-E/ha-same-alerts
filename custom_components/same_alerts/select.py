"""Receiver gain control, for receivers that accept gain commands over MQTT."""
from __future__ import annotations

from homeassistant.components import mqtt
from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import signal_receiver
from .entity import SameEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    if entry.runtime_data.receiver_specific:
        async_add_entities([GainSelect(entry)])


def gain_options(status: dict) -> list[str]:
    """The receiver's gain choices from its status message, or [] if it has none."""
    options = status.get("gain_options")
    if not isinstance(options, list):
        return []
    return [o for o in options if isinstance(o, str) and o]


class GainSelect(SameEntity, SelectEntity):
    """Tuner gain: the receiver advertises its choices in its status message."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry) -> None:
        super().__init__(entry, "gain")
        self._attr_options = []

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, signal_receiver(self._entry.entry_id), self._refresh)
        )
        self._refresh()

    @callback
    def _refresh(self) -> None:
        status = self._data.status
        self._attr_options = gain_options(status)
        gain = status.get("gain")
        self._attr_current_option = gain if gain in self._attr_options else None
        self._attr_available = bool(self._attr_options) and self._data.availability != "offline"
        if self.hass:
            self.async_write_ha_state()

    async def async_select_option(self, option: str) -> None:
        # The receiver confirms by publishing its status with the new gain.
        await mqtt.async_publish(self.hass, f"{self._data.base_topic}/set/gain", option, qos=1, retain=False)
