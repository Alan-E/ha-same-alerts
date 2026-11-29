"""Config and options flow for SAME Weather Radio Alerts."""
from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    ANY_RECEIVER,
    CONF_ALLOW_UNKNOWN,
    CONF_CRITICAL,
    CONF_EVENTS,
    CONF_LOCATIONS,
    CONF_RECEIVER_ID,
    CONF_TOPIC_PREFIX,
    CONF_UPDATE_MODE,
    CRITICAL_CHOICES,
    DEFAULT_CRITICAL,
    DEFAULT_EVENTS,
    DEFAULT_RECEIVER_ID,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
    UPDATE_MODES,
)
from .core.alerts import UPDATE_SAME
from .core.codes import SIGNIFICANCE_LEVELS, SIGNIFICANCE_NAMES, all_known_events
from .core.same import location_options

LOCATION_RE = re.compile(r"^\d{6}$")
RECEIVER_RE = re.compile(r"^[a-z0-9_]+$")
PREFIX_RE = re.compile(r"^[^#+]+$")


def _event_options() -> list[SelectOptionDict]:
    events = all_known_events()
    order = sorted(events, key=lambda c: (-SIGNIFICANCE_LEVELS[events[c][1]], events[c][0]))
    return [
        SelectOptionDict(value=code, label=f"{events[code][0]} ({code}) · {SIGNIFICANCE_NAMES[events[code][1]]}")
        for code in order
    ]


def _location_options(selected) -> list[SelectOptionDict]:
    codes = [c.strip() for c in selected if isinstance(c, str) and c.strip()]
    return [SelectOptionDict(value=code, label=label) for code, label in location_options(codes)]


def _filter_schema(defaults: dict[str, Any]) -> dict:
    selected = defaults.get(CONF_LOCATIONS, [])
    return {
        vol.Required(CONF_LOCATIONS, default=selected): SelectSelector(
            SelectSelectorConfig(options=_location_options(selected), multiple=True, custom_value=True,
                                 mode=SelectSelectorMode.DROPDOWN, sort=False)
        ),
        vol.Required(CONF_EVENTS, default=defaults.get(CONF_EVENTS, DEFAULT_EVENTS)): SelectSelector(
            SelectSelectorConfig(options=_event_options(), multiple=True, mode=SelectSelectorMode.DROPDOWN)
        ),
        vol.Required(CONF_ALLOW_UNKNOWN, default=defaults.get(CONF_ALLOW_UNKNOWN, True)): BooleanSelector(),
        # Form values are lowercase (translation keys must be); stored values are the SAME letters.
        vol.Required(CONF_CRITICAL, default=[s.lower() for s in defaults.get(CONF_CRITICAL, DEFAULT_CRITICAL)]): SelectSelector(
            SelectSelectorConfig(options=[s.lower() for s in CRITICAL_CHOICES], multiple=True, translation_key="significance",
                                 mode=SelectSelectorMode.LIST)
        ),
        vol.Required(CONF_UPDATE_MODE, default=defaults.get(CONF_UPDATE_MODE, UPDATE_SAME)): SelectSelector(
            SelectSelectorConfig(options=UPDATE_MODES, translation_key="update_mode",
                                 mode=SelectSelectorMode.LIST)
        ),
    }


def _validate_filters(user_input: dict[str, Any]) -> tuple[dict[str, str], dict[str, Any]]:
    errors: dict[str, str] = {}
    locations = sorted({loc.strip() for loc in user_input.get(CONF_LOCATIONS, []) if loc.strip()})
    if not locations:
        errors[CONF_LOCATIONS] = "no_locations"
    elif not all(LOCATION_RE.match(loc) for loc in locations):
        errors[CONF_LOCATIONS] = "invalid_location"
    if not user_input.get(CONF_EVENTS):
        errors[CONF_EVENTS] = "no_events"
    cleaned = {
        CONF_LOCATIONS: locations,
        CONF_EVENTS: sorted(user_input.get(CONF_EVENTS, [])),
        CONF_ALLOW_UNKNOWN: bool(user_input.get(CONF_ALLOW_UNKNOWN, True)),
        CONF_CRITICAL: [s.upper() for s in user_input.get(CONF_CRITICAL, [])],
        CONF_UPDATE_MODE: user_input.get(CONF_UPDATE_MODE, UPDATE_SAME),
    }
    return errors, cleaned


class SameAlertsConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not await mqtt.async_wait_for_mqtt_client(self.hass):
            return self.async_abort(reason="mqtt_not_ready")

        errors: dict[str, str] = {}
        if user_input is not None:
            prefix = user_input[CONF_TOPIC_PREFIX].strip().strip("/")
            receiver = user_input[CONF_RECEIVER_ID].strip().lower()
            if not prefix or not PREFIX_RE.match(prefix):
                errors[CONF_TOPIC_PREFIX] = "invalid_prefix"
            if receiver != ANY_RECEIVER and not RECEIVER_RE.match(receiver):
                errors[CONF_RECEIVER_ID] = "invalid_receiver"
            filter_errors, options = _validate_filters(user_input)
            errors.update(filter_errors)
            if not errors:
                await self.async_set_unique_id(f"{prefix}/{receiver}")
                self._abort_if_unique_id_configured()
                title = "SAME Alerts" if receiver == DEFAULT_RECEIVER_ID else f"SAME Alerts ({receiver})"
                return self.async_create_entry(
                    title=title,
                    data={CONF_TOPIC_PREFIX: prefix, CONF_RECEIVER_ID: receiver},
                    options=options,
                )

        defaults = user_input or {}
        schema = vol.Schema({
            vol.Required(CONF_TOPIC_PREFIX, default=defaults.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX)):
                TextSelector(),
            vol.Required(CONF_RECEIVER_ID, default=defaults.get(CONF_RECEIVER_ID, DEFAULT_RECEIVER_ID)):
                TextSelector(),
            **_filter_schema(defaults),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> SameAlertsOptionsFlow:
        return SameAlertsOptionsFlow()


class SameAlertsOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors, options = _validate_filters(user_input)
            if not errors:
                return self.async_create_entry(data=options)
        defaults = user_input or dict(self.config_entry.options)
        return self.async_show_form(step_id="init", data_schema=vol.Schema(_filter_schema(defaults)),
                                    errors=errors)
