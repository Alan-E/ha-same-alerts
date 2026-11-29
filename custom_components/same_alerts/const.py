"""Constants for the SAME Weather Radio Alerts integration."""
from __future__ import annotations

from .core.alerts import UPDATE_NONE, UPDATE_NORMAL, UPDATE_SAME
from .core.codes import (
    SIG_EMERGENCY,
    SIG_STATEMENT,
    SIG_WARNING,
    SIG_WATCH,
    TEST_EVENT_CODES,
    all_known_events,
)

DOMAIN = "same_alerts"

CONF_TOPIC_PREFIX = "topic_prefix"
CONF_RECEIVER_ID = "receiver_id"
CONF_LOCATIONS = "locations"
CONF_EVENTS = "events"
CONF_ALLOW_UNKNOWN = "allow_unknown_events"
CONF_CRITICAL = "critical_significance"
CONF_UPDATE_MODE = "update_mode"

DEFAULT_TOPIC_PREFIX = "same"
DEFAULT_RECEIVER_ID = "same"
ANY_RECEIVER = "+"

DEFAULT_EVENTS = sorted(code for code in all_known_events() if code not in TEST_EVENT_CODES)
DEFAULT_CRITICAL = [SIG_WARNING]
CRITICAL_CHOICES = [SIG_WARNING, SIG_EMERGENCY, SIG_WATCH, SIG_STATEMENT]
UPDATE_MODES = [UPDATE_SAME, UPDATE_NORMAL, UPDATE_NONE]

STORAGE_VERSION = 1
EXPIRY_CHECK_SECONDS = 30

EVENT_TYPE_NEW = "new"
EVENT_TYPE_UPDATE = "update"
EVENT_TYPE_CLIP = "clip"


def signal_alert(entry_id: str) -> str:
    return f"{DOMAIN}_{entry_id}_alert"


def signal_update(entry_id: str) -> str:
    return f"{DOMAIN}_{entry_id}_update"


def signal_receiver(entry_id: str) -> str:
    return f"{DOMAIN}_{entry_id}_receiver"
