"""Alert tracking: duplicates, filters, updates, expiry. No Home Assistant imports.

Implements "Integration behaviour" in docs/mqtt-schema.md.
"""
from __future__ import annotations

import datetime as dt
import hashlib
from dataclasses import asdict, dataclass, field

from .codes import (
    SIG_UNKNOWN,
    SIG_WARNING,
    SIGNIFICANCE_LEVELS,
    SIGNIFICANCE_NAMES,
    TEST_EVENT_CODES,
    all_known_events,
    effective_significance,
)

from .same import HeaderError, location_names, locations_overlap, matching_locations, parse_header

SUPPORTED_SCHEMA_VERSIONS = (1,)

# Result kinds
NEW = "new"
UPDATE = "update"
REPEAT = "repeat"
CLIP = "clip"
IGNORED = "ignored"
INVALID = "invalid"
UNSUPPORTED = "unsupported"

# Notify levels
CRITICAL = "critical"
NORMAL = "normal"
NONE = "none"

# Update notification modes
UPDATE_SAME = "same_as_new"
UPDATE_NORMAL = "normal"
UPDATE_NONE = "none"

KEEP_AFTER_EXPIRY = dt.timedelta(hours=24)

# superseded_by value for alerts ended by the clear action
CLEARED = "cleared"

# Codes the user can pick; anything else counts as unknown for filtering.
SELECTABLE_EVENTS = frozenset(all_known_events())


@dataclass
class Settings:
    locations: list[str]
    events: list[str]                     # allowed event codes
    allow_unknown_events: bool = True     # codes not in the tables
    critical_significance: list[str] = field(default_factory=lambda: [SIG_WARNING])
    update_mode: str = UPDATE_SAME


@dataclass
class Alert:
    key: str
    header: str
    originator_code: str
    originator: str | None
    event_code: str
    event: str
    significance: str
    station: str
    locations: list[str]
    matched_locations: list[str]
    issued: str
    expires: str
    received: str
    receiver_id: str | None = None
    clip_url: str | None = None
    clip_duration: float | None = None
    updates: str | None = None
    superseded_by: str | None = None
    superseded_locations: list[str] = field(default_factory=list)

    @property
    def expires_dt(self) -> dt.datetime:
        return dt.datetime.fromisoformat(self.expires)

    @property
    def issued_dt(self) -> dt.datetime:
        return dt.datetime.fromisoformat(self.issued)

    @property
    def active_locations(self) -> list[str]:
        return [loc for loc in self.matched_locations if loc not in self.superseded_locations]

    def is_active(self, now: dt.datetime) -> bool:
        return self.expires_dt > now and bool(self.active_locations)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["significance_name"] = SIGNIFICANCE_NAMES.get(self.significance, "Unknown")
        d["significance_level"] = SIGNIFICANCE_LEVELS.get(self.significance, 5)
        d["active_locations"] = self.active_locations
        d["location_names"] = location_names(self.locations)
        d["active_location_names"] = location_names(self.active_locations)
        return d


@dataclass
class Result:
    kind: str
    alert: Alert | None = None
    notify: str = NONE
    reason: str | None = None
    updated_alert: Alert | None = None  # the earlier alert an update supersedes


def _parse_time(value, default: dt.datetime) -> dt.datetime:
    if isinstance(value, str):
        try:
            t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
            if t.tzinfo:
                return t.astimezone(dt.timezone.utc)
        except ValueError:
            pass
    return default


class AlertTracker:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.alerts: dict[str, Alert] = {}

    # ---- persistence -------------------------------------------------------
    def to_dict(self) -> dict:
        return {"alerts": [asdict(a) for a in self.alerts.values()]}

    def load(self, data: dict | None) -> None:
        self.alerts = {}
        for raw in (data or {}).get("alerts", []):
            try:
                alert = Alert(**raw)
            except TypeError:
                continue
            self.alerts[alert.key] = alert

    # ---- queries -----------------------------------------------------------
    def active(self, now: dt.datetime) -> list[Alert]:
        alerts = [a for a in self.alerts.values() if a.is_active(now)]
        return sorted(alerts, key=lambda a: (-SIGNIFICANCE_LEVELS.get(effective_significance(a.significance), 0),
                                             a.expires))

    def clear(self, now: dt.datetime) -> int:
        """End every active alert now. Returns how many were cleared.

        Cleared alerts are kept until they expire, so the same header heard
        again stays a silent repeat instead of notifying a second time.
        """
        cleared = 0
        for alert in self.alerts.values():
            if alert.is_active(now):
                alert.superseded_locations = sorted(set(alert.matched_locations))
                alert.superseded_by = CLEARED
                cleared += 1
        return cleared

    def prune(self, now: dt.datetime) -> bool:
        """Forget alerts long expired. Returns True if anything was removed."""
        old = [k for k, a in self.alerts.items() if a.expires_dt + KEEP_AFTER_EXPIRY < now]
        for k in old:
            del self.alerts[k]
        return bool(old)

    # ---- processing --------------------------------------------------------
    def _event_allowed(self, code: str) -> bool:
        if code in SELECTABLE_EVENTS:
            return code in self.settings.events
        return code not in TEST_EVENT_CODES and self.settings.allow_unknown_events

    def _notify_level(self, alert: Alert, is_update: bool) -> str:
        sig = effective_significance(alert.significance)
        base = CRITICAL if sig in self.settings.critical_significance else NORMAL
        if not is_update or self.settings.update_mode == UPDATE_SAME:
            return base
        if self.settings.update_mode == UPDATE_NORMAL:
            return NORMAL
        return NONE

    def process(self, msg: dict, now: dt.datetime | None = None) -> Result:
        now = now or dt.datetime.now(dt.timezone.utc)
        if not isinstance(msg, dict):
            return Result(INVALID, reason="payload is not a JSON object")
        version = msg.get("schema_version")
        if not isinstance(version, int) or isinstance(version, bool):
            return Result(INVALID, reason="missing or non-integer schema_version")
        if version not in SUPPORTED_SCHEMA_VERSIONS:
            return Result(UNSUPPORTED, reason="schema_version %s not supported" % version)
        if msg.get("type") != "alert":
            return Result(INVALID, reason="type is not 'alert'")
        header = msg.get("header")
        if not isinstance(header, str):
            return Result(INVALID, reason="missing header")

        received = _parse_time(msg.get("received"), now)
        try:
            parsed = parse_header(header, reference=received)
        except HeaderError as exc:
            return Result(INVALID, reason=str(exc))

        key = hashlib.sha1(parsed.header.encode()).hexdigest()
        clip_url = msg.get("clip_url") if isinstance(msg.get("clip_url"), str) else None
        clip_duration = msg.get("clip_duration") if isinstance(msg.get("clip_duration"), (int, float)) else None

        existing = self.alerts.get(key)
        if existing:
            if clip_url and not existing.clip_url:
                existing.clip_url = clip_url
                existing.clip_duration = clip_duration
                return Result(CLIP, existing)
            return Result(REPEAT, existing)

        if not self._event_allowed(parsed.event_code):
            return Result(IGNORED, reason="event %s not selected" % parsed.event_code)
        matched = matching_locations(parsed.locations, self.settings.locations)
        if not matched:
            return Result(IGNORED, reason="no configured location")
        if parsed.expires <= now:
            return Result(IGNORED, reason="already expired")

        significance = parsed.significance
        if significance == SIG_UNKNOWN and isinstance(msg.get("significance"), str):
            significance = msg["significance"] if msg["significance"] in SIGNIFICANCE_NAMES else SIG_UNKNOWN
        event_name = parsed.event or (msg.get("event") if isinstance(msg.get("event"), str) else None) \
            or parsed.event_code

        alert = Alert(
            key=key,
            header=parsed.header,
            originator_code=parsed.originator_code,
            originator=parsed.originator,
            event_code=parsed.event_code,
            event=event_name,
            significance=significance,
            station=parsed.station,
            locations=list(parsed.locations),
            matched_locations=matched,
            issued=parsed.issued.isoformat(),
            expires=parsed.expires.isoformat(),
            received=received.isoformat(),
            receiver_id=msg.get("receiver_id") if isinstance(msg.get("receiver_id"), str) else None,
            clip_url=clip_url,
            clip_duration=clip_duration,
        )

        target = self._find_update_target(alert, now)
        if target:
            alert.updates = target.key
            taken = [loc for loc in target.active_locations
                     if locations_overlap([loc], alert.matched_locations)]
            target.superseded_locations = sorted(set(target.superseded_locations) | set(taken))
            if not target.active_locations:
                target.superseded_by = alert.key
            self.alerts[key] = alert
            return Result(UPDATE, alert, self._notify_level(alert, True), updated_alert=target)

        self.alerts[key] = alert
        return Result(NEW, alert, self._notify_level(alert, False))

    def _find_update_target(self, alert: Alert, now: dt.datetime) -> Alert | None:
        candidates = [
            a for a in self.alerts.values()
            if a.is_active(now)
            and a.originator_code == alert.originator_code
            and a.event_code == alert.event_code
            and a.station == alert.station
            and locations_overlap(a.active_locations, alert.matched_locations)
        ]
        return max(candidates, key=lambda a: a.issued_dt) if candidates else None
