"""SAME event, originator and significance tables.

Event codes and significance levels follow the `sameplace` crate of the
sameold project (https://github.com/cbs228/sameold, MIT/Apache-2.0), which
follows NWSI 10-1712. Lookup order is the same as sameplace: exact
three-character code, then two-character phenomenon + significance letter,
then significance letter only.
"""
from __future__ import annotations

SIG_TEST = "T"
SIG_STATEMENT = "S"
SIG_EMERGENCY = "E"
SIG_WATCH = "A"
SIG_WARNING = "W"
SIG_UNKNOWN = ""

SIGNIFICANCE_NAMES = {
    SIG_TEST: "Test",
    SIG_STATEMENT: "Statement",
    SIG_EMERGENCY: "Emergency",
    SIG_WATCH: "Watch",
    SIG_WARNING: "Warning",
    SIG_UNKNOWN: "Unknown",
}

SIGNIFICANCE_LEVELS = {
    SIG_TEST: 0,
    SIG_STATEMENT: 1,
    SIG_EMERGENCY: 2,
    SIG_WATCH: 3,
    SIG_WARNING: 4,
    SIG_UNKNOWN: 5,
}

# Exact three-character codes: (name, significance).
EVENTS3: dict[str, tuple[str, str]] = {
    # national activations
    "EAN": ("National Emergency Message", SIG_WARNING),
    "NIC": ("National Information Center", SIG_STATEMENT),
    # tests (DMO is a Warning by significance, but it is a test)
    "DMO": ("Practice/Demo Warning", SIG_WARNING),
    "NAT": ("National Audible Test", SIG_TEST),
    "NPT": ("National Periodic Test", SIG_TEST),
    "NST": ("National Silent Test", SIG_TEST),
    "RMT": ("Required Monthly Test", SIG_TEST),
    "RWT": ("Required Weekly Test", SIG_TEST),
    # civil authority
    "ADR": ("Administrative Message", SIG_STATEMENT),
    "BLU": ("Blue Alert", SIG_WARNING),
    "CAE": ("Child Abduction Emergency", SIG_EMERGENCY),
    "CDW": ("Civil Danger Warning", SIG_WARNING),
    "CEM": ("Civil Emergency Message", SIG_WARNING),
    "EQW": ("Earthquake Warning", SIG_WARNING),
    "EVI": ("Evacuation Immediate", SIG_WARNING),
    "FRW": ("Fire Warning", SIG_WARNING),
    "HMW": ("Hazardous Materials Warning", SIG_WARNING),
    "LAE": ("Local Area Emergency", SIG_EMERGENCY),
    "LEW": ("Law Enforcement Warning", SIG_WARNING),
    "NMN": ("Network Notification Message", SIG_STATEMENT),
    "NUW": ("Nuclear Power Plant Warning", SIG_WARNING),
    "RHW": ("Radiological Hazard Warning", SIG_WARNING),
    "SPW": ("Shelter In-Place Warning", SIG_WARNING),
    "TOE": ("911 Telephone Outage Emergency", SIG_EMERGENCY),
    "VOW": ("Volcano Warning", SIG_WARNING),
    # weather, three-character
    "HLS": ("Hurricane Local Statement", SIG_STATEMENT),
    "SPS": ("Special Weather Statement", SIG_STATEMENT),
    "SVR": ("Severe Thunderstorm Warning", SIG_WARNING),
    "SVS": ("Severe Weather Statement", SIG_STATEMENT),
    "TOR": ("Tornado Warning", SIG_WARNING),
    "FSW": ("Flash Freeze Warning", SIG_WARNING),  # Canada only
}

# Two-character phenomenon codes; the third character is the significance.
PHENOMENA2: dict[str, str] = {
    "AV": "Avalanche",
    "BZ": "Blizzard",
    "CF": "Coastal Flood",
    "DS": "Dust Storm",
    "EW": "Extreme Wind",
    "FF": "Flash Flood",
    "FL": "Flood",
    "FZ": "Freeze",
    "HU": "Hurricane",
    "HW": "High Wind",
    "SM": "Special Marine",
    "SQ": "Snow Squall",
    "SS": "Storm Surge",
    "SV": "Severe Thunderstorm",
    "TO": "Tornado",
    "TR": "Tropical Storm",
    "TS": "Tsunami",
    "WS": "Winter Storm",
}

# Two-character codes in use with each significance (NWSI 10-1712 list).
KNOWN_TWO_CHAR_CODES = (
    "AVA", "AVW", "BZW", "CFA", "CFW", "DSW", "EWW", "FFA", "FFS", "FFW",
    "FLA", "FLS", "FLW", "FZW", "HUA", "HUW", "HWA", "HWW", "SMW", "SQW",
    "SSA", "SSW", "SVA", "TOA", "TRA", "TRW", "TSA", "TSW", "WSA", "WSW",
)

# Codes that are tests regardless of significance. Off by default.
TEST_EVENT_CODES = frozenset({"RWT", "RMT", "DMO", "NPT", "NAT", "NST"})

ORIGINATORS = {
    "PEP": "Primary Entry Point System",
    "CIV": "Civil authorities",
    "WXR": "National Weather Service",
    "EAS": "Broadcast station or cable system",
}


def lookup_event(code: str) -> tuple[str | None, str, bool]:
    """Return (name, significance, known) for a three-character event code.

    name is None when the phenomenon is unknown. An unknown significance
    letter gives SIG_UNKNOWN.
    """
    code = (code or "").upper()
    if len(code) != 3:
        return None, SIG_UNKNOWN, False
    if code in EVENTS3:
        name, sig = EVENTS3[code]
        return name, sig, True
    sig = code[2] if code[2] in SIGNIFICANCE_NAMES and code[2] else SIG_UNKNOWN
    phenom = PHENOMENA2.get(code[:2])
    if phenom:
        return "%s %s" % (phenom, SIGNIFICANCE_NAMES[sig]), sig, sig != SIG_UNKNOWN
    return None, sig, False


def all_known_events() -> dict[str, tuple[str, str]]:
    """Every known event code -> (name, significance), for selection lists."""
    out = dict(EVENTS3)
    for code in KNOWN_TWO_CHAR_CODES:
        name, sig, _ = lookup_event(code)
        out[code] = (name or code, sig)
    return out


def effective_significance(sig: str) -> str:
    """Unknown significance is treated as a Warning (sameplace guidance)."""
    return SIG_WARNING if sig == SIG_UNKNOWN else sig
