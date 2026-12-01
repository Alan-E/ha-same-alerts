"""SAME header parsing and location matching. No Home Assistant imports."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from .codes import ORIGINATORS, lookup_event
from .fips_data import COUNTIES, STATES
from .marine_data import MARINE_AREAS, MARINE_ZONES

# ZCZC-ORG-EEE-PSSCCC(-PSSCCC...)+TTTT-JJJHHMM-LLLLLLLL-
HEADER_RE = re.compile(
    r"^ZCZC-(?P<org>[A-Z]{3})-(?P<evt>[A-Z0-9]{3})-(?P<locs>\d{6}(?:-\d{6})*)"
    r"\+(?P<dur>\d{4})-(?P<issue>\d{7})-(?P<station>[^-]{1,8})-?$"
)
LOCATION_RE = re.compile(r"^\d{6}$")


class HeaderError(ValueError):
    """The header is not a valid SAME header."""


@dataclass(frozen=True)
class ParsedHeader:
    header: str
    originator_code: str
    originator: str | None
    event_code: str
    event: str | None
    significance: str
    event_known: bool
    locations: tuple[str, ...]
    duration: dt.timedelta
    issued: dt.datetime
    expires: dt.datetime
    station: str


def _issue_time(jjjhhmm: str, reference: dt.datetime) -> dt.datetime:
    """Julian day + HHMM (UTC) → datetime, choosing the year nearest reference."""
    day, hour, minute = int(jjjhhmm[:3]), int(jjjhhmm[3:5]), int(jjjhhmm[5:7])
    if not (1 <= day <= 366 and hour < 24 and minute < 60):
        raise HeaderError("bad issue time %s" % jjjhhmm)
    best = None
    for year in (reference.year - 1, reference.year, reference.year + 1):
        try:
            cand = dt.datetime(year, 1, 1, hour, minute, tzinfo=dt.timezone.utc) + dt.timedelta(days=day - 1)
        except OverflowError:
            continue
        if cand.year != year:  # day 366 in a non-leap year
            continue
        if best is None or abs(cand - reference) < abs(best - reference):
            best = cand
    if best is None:
        raise HeaderError("bad issue time %s" % jjjhhmm)
    return best


def parse_header(header: str, reference: dt.datetime | None = None) -> ParsedHeader:
    """Parse a SAME header. reference (aware) picks the year; default now."""
    header = (header or "").strip()
    m = HEADER_RE.match(header)
    if not m:
        raise HeaderError("not a SAME header: %r" % header[:80])
    reference = reference or dt.datetime.now(dt.timezone.utc)
    dur = m["dur"]
    hours, minutes = int(dur[:2]), int(dur[2:])
    if minutes >= 60:
        raise HeaderError("bad valid period %s" % dur)
    duration = dt.timedelta(hours=hours, minutes=minutes)
    issued = _issue_time(m["issue"], reference)
    name, sig, known = lookup_event(m["evt"])
    return ParsedHeader(
        header=header,
        originator_code=m["org"],
        originator=ORIGINATORS.get(m["org"]),
        event_code=m["evt"],
        event=name,
        significance=sig,
        event_known=known,
        locations=tuple(m["locs"].split("-")),
        duration=duration,
        issued=issued,
        expires=issued + duration,
        station=m["station"],
    )


# P digit of PSSCCC: part of the county (0 = whole county)
COUNTY_PARTS = {
    "1": "Northwest", "2": "North", "3": "Northeast", "4": "West", "5": "Central",
    "6": "East", "7": "Southwest", "8": "South", "9": "Southeast",
}


def location_name(code: str) -> str:
    """PSSCCC → readable place, e.g. 'Charlotte County, FL' or, for a marine zone,
    'Charlotte Harbor and Pine Island Sound'. Unknown codes are returned as-is."""
    if not isinstance(code, str) or not LOCATION_RE.match(code):
        return str(code)
    if code == "000000":
        return "United States"
    part, state, county = code[0], code[1:3], code[3:]
    if state in MARINE_AREAS:  # marine areas use their own 'state' numbers (57-98)
        if part != "0":
            return code
        if county == "000":
            return f"All {MARINE_AREAS[state][1]} marine zones"
        return MARINE_ZONES.get(state + county, code)
    st = STATES.get(state)
    if not st:
        return code
    if county == "000":
        return f"All of {st[1]}" if part == "0" else code
    name = COUNTIES.get(state + county)
    if not name:
        return code
    prefix = COUNTY_PARTS.get(part, "")
    return f"{prefix + ' ' if prefix else ''}{name}, {st[0]}"


def location_names(codes) -> list[str]:
    return [location_name(c) for c in codes]


def location_label(code: str) -> str:
    """'Charlotte County, FL (012015)'; just the code when it has no name."""
    name = location_name(code)
    return code if name == code else f"{name} ({code})"


_BASE_OPTIONS: list[tuple[str, str]] | None = None


def location_options(selected=()) -> list[tuple[str, str]]:
    """(code, label) for every state and county (by state, then county name), then every
    marine area and zone (by area, then zone name).

    Codes in `selected` that are not in the table (county parts, codes not in the NWS lists)
    are added first, so saved settings still show.
    """
    global _BASE_OPTIONS
    if _BASE_OPTIONS is None:
        by_state: dict[str, list[tuple[str, str]]] = {}
        for fips5, name in COUNTIES.items():
            by_state.setdefault(fips5[:2], []).append((name, "0" + fips5))
        opts = []
        for state, (_abbr, state_name) in sorted(STATES.items(), key=lambda kv: kv[1][1]):
            whole = f"0{state}000"
            opts.append((whole, location_label(whole)))
            opts += [(code, location_label(code)) for _name, code in sorted(by_state.get(state, []))]
        by_area: dict[str, list[tuple[str, str]]] = {}
        for num, name in MARINE_ZONES.items():
            by_area.setdefault(num[:2], []).append((name, "0" + num))
        for area in sorted(MARINE_AREAS, key=lambda a: MARINE_AREAS[a][1]):
            whole = f"0{area}000"
            opts.append((whole, location_label(whole)))
            opts += [(code, location_label(code)) for _name, code in sorted(by_area.get(area, []))]
        _BASE_OPTIONS = opts
    known = {code for code, _ in _BASE_OPTIONS}
    extra = [(c, location_label(c)) for c in dict.fromkeys(selected) if c not in known]
    return extra + _BASE_OPTIONS


def location_matches(a: str, b: str) -> bool:
    """True when two PSSCCC codes can refer to the same place.

    000000 is the whole US; SS000 (county 000) is a whole state; P=0 is a
    whole county. Symmetric.
    """
    if a == "000000" or b == "000000":
        return True
    if a[1:3] != b[1:3]:
        return False
    if a[3:] == "000" or b[3:] == "000":
        return True
    if a[3:] != b[3:]:
        return False
    return a[0] == "0" or b[0] == "0" or a[0] == b[0]


def matching_locations(alert_locations, configured) -> list[str]:
    """Alert location codes that match any configured code."""
    return [loc for loc in alert_locations if any(location_matches(loc, c) for c in configured)]


def locations_overlap(first, second) -> bool:
    return any(location_matches(a, b) for a in first for b in second)
