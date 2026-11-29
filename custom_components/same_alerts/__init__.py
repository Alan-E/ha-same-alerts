"""SAME Weather Radio Alerts: off-air NOAA alerts received over MQTT."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import timedelta

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ConfigEntryNotReady, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.typing import ConfigType
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    ANY_RECEIVER,
    CONF_ALLOW_UNKNOWN,
    CONF_CRITICAL,
    CONF_EVENTS,
    CONF_LOCATIONS,
    CONF_RECEIVER_ID,
    CONF_TOPIC_PREFIX,
    CONF_UPDATE_MODE,
    DEFAULT_CRITICAL,
    DEFAULT_EVENTS,
    DOMAIN,
    EXPIRY_CHECK_SECONDS,
    STORAGE_VERSION,
    signal_alert,
    signal_receiver,
    signal_update,
)
from .core.alerts import (
    IGNORED,
    INVALID,
    REPEAT,
    UNSUPPORTED,
    UPDATE_SAME,
    AlertTracker,
    Settings,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.EVENT, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_CLEAR_ALERTS = "clear_alerts"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
CLEAR_SCHEMA = vol.Schema({vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string})


@dataclass
class SameData:
    """Runtime data for one config entry (one receiver topic)."""

    tracker: AlertTracker
    store: Store
    base_topic: str
    receiver_specific: bool
    availability: str | None = None
    status: dict = field(default_factory=dict)


type SameConfigEntry = ConfigEntry[SameData]


def settings_from_options(options: dict) -> Settings:
    return Settings(
        locations=list(options.get(CONF_LOCATIONS, [])),
        events=list(options.get(CONF_EVENTS, DEFAULT_EVENTS)),
        allow_unknown_events=options.get(CONF_ALLOW_UNKNOWN, True),
        critical_significance=list(options.get(CONF_CRITICAL, DEFAULT_CRITICAL)),
        update_mode=options.get(CONF_UPDATE_MODE, UPDATE_SAME),
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the clear_alerts action."""

    async def clear_alerts(call: ServiceCall) -> ServiceResponse:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        wanted = call.data.get(ATTR_CONFIG_ENTRY_ID)
        if wanted:
            entries = [e for e in entries if e.entry_id == wanted]
            if not entries:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="entry_not_found",
                    translation_placeholders={"entry_id": wanted},
                )
        now = dt_util.utcnow()
        cleared = 0
        for entry in entries:
            data: SameData = entry.runtime_data
            count = data.tracker.clear(now)
            if count:
                await data.store.async_save(data.tracker.to_dict())
                async_dispatcher_send(hass, signal_update(entry.entry_id))
            cleared += count
        _LOGGER.info("Cleared %d active alert(s)", cleared)
        return {"cleared": cleared}

    hass.services.async_register(
        DOMAIN, SERVICE_CLEAR_ALERTS, clear_alerts, schema=CLEAR_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SameConfigEntry) -> bool:
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady("MQTT is not available")

    prefix = entry.data[CONF_TOPIC_PREFIX]
    receiver = entry.data[CONF_RECEIVER_ID]
    base = f"{prefix}/{receiver}"
    tracker = AlertTracker(settings_from_options(dict(entry.options)))
    store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
    tracker.load(await store.async_load())
    tracker.prune(dt_util.utcnow())
    data = SameData(tracker, store, base, receiver != ANY_RECEIVER)
    entry.runtime_data = data

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    issue_id = f"unsupported_schema_{entry.entry_id}"

    @callback
    def on_alert(msg: mqtt.ReceiveMessage) -> None:
        try:
            payload = json.loads(msg.payload)
        except (TypeError, ValueError):
            _LOGGER.warning("Ignoring non-JSON message on %s", msg.topic)
            return
        result = tracker.process(payload, dt_util.utcnow())
        if result.kind == UNSUPPORTED:
            _LOGGER.warning("%s on %s", result.reason, msg.topic)
            ir.async_create_issue(
                hass, DOMAIN, issue_id, is_fixable=False, severity=ir.IssueSeverity.WARNING,
                translation_key="unsupported_schema",
                translation_placeholders={"version": str(payload.get("schema_version")), "topic": msg.topic},
            )
            return
        if result.kind == INVALID:
            _LOGGER.warning("Invalid alert on %s: %s", msg.topic, result.reason)
            return
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        if result.kind in (IGNORED, REPEAT):
            _LOGGER.debug("Alert %s on %s: %s", result.kind, msg.topic, result.reason or "")
            return
        _LOGGER.info("Alert %s: %s (%s)", result.kind, result.alert.event, result.alert.header)
        store.async_delay_save(tracker.to_dict, 1)
        async_dispatcher_send(hass, signal_alert(entry.entry_id), result)
        async_dispatcher_send(hass, signal_update(entry.entry_id))

    entry.async_on_unload(await mqtt.async_subscribe(hass, f"{base}/alert", on_alert, qos=1))

    if data.receiver_specific:
        @callback
        def on_availability(msg: mqtt.ReceiveMessage) -> None:
            data.availability = msg.payload if isinstance(msg.payload, str) else None
            async_dispatcher_send(hass, signal_receiver(entry.entry_id))

        @callback
        def on_status(msg: mqtt.ReceiveMessage) -> None:
            try:
                status = json.loads(msg.payload)
            except (TypeError, ValueError):
                return
            if isinstance(status, dict):
                data.status = status
                async_dispatcher_send(hass, signal_receiver(entry.entry_id))

        entry.async_on_unload(await mqtt.async_subscribe(hass, f"{base}/availability", on_availability, qos=1))
        entry.async_on_unload(await mqtt.async_subscribe(hass, f"{base}/status", on_status, qos=0))

    @callback
    def check_expiry(_now) -> None:
        if tracker.prune(dt_util.utcnow()):
            store.async_delay_save(tracker.to_dict, 1)
        async_dispatcher_send(hass, signal_update(entry.entry_id))

    entry.async_on_unload(
        async_track_time_interval(hass, check_expiry, timedelta(seconds=EXPIRY_CHECK_SECONDS))
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: SameConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SameConfigEntry) -> bool:
    await entry.runtime_data.store.async_save(entry.runtime_data.tracker.to_dict())
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: SameConfigEntry) -> None:
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
