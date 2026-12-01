"""Unit tests for the pure SAME logic (no Home Assistant needed)."""
import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "same_alerts"))

from core import alerts as A  # noqa: E402
from core.codes import lookup_event  # noqa: E402
from core.same import HeaderError, location_label, location_matches, location_name, location_options, parse_header  # noqa: E402,E501

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 11, 29, 16, 30, tzinfo=UTC)  # day 333


def hdr(evt="SVR", locs=("012015",), dur="0045", issue="3331625", station="KTBW/NWS", org="WXR"):
    return "ZCZC-%s-%s-%s+%s-%s-%s-" % (org, evt, "-".join(locs), dur, issue, station)


def msg(header, **extra):
    return dict({"schema_version": 1, "type": "alert", "header": header}, **extra)


def tracker(**kw):
    s = A.Settings(locations=kw.pop("locations", ["012015"]),
                   events=kw.pop("events", ["SVR", "TOR", "HUA", "HUW", "FFW", "DMO"]), **kw)
    return A.AlertTracker(s)


# ---- codes ------------------------------------------------------------------
@pytest.mark.parametrize("code,name,sig", [
    ("SVR", "Severe Thunderstorm Warning", "W"),
    ("HUA", "Hurricane Watch", "A"),
    ("FFS", "Flash Flood Statement", "S"),
    ("RWT", "Required Weekly Test", "T"),
    ("DMO", "Practice/Demo Warning", "W"),
    ("CAE", "Child Abduction Emergency", "E"),
])
def test_lookup_known(code, name, sig):
    assert lookup_event(code)[:2] == (name, sig)


def test_lookup_unknown_phenomenon_uses_last_letter():
    assert lookup_event("XXW") == (None, "W", False)
    assert lookup_event("XXQ") == (None, "", False)


# ---- header -----------------------------------------------------------------
def test_parse_header_fields_and_times():
    p = parse_header(hdr(locs=("012015", "012027")), reference=NOW)
    assert p.event_code == "SVR" and p.significance == "W"
    assert p.locations == ("012015", "012027")
    assert p.issued == dt.datetime(2026, 11, 29, 16, 25, tzinfo=UTC)
    assert p.expires == dt.datetime(2026, 11, 29, 17, 10, tzinfo=UTC)
    assert p.station == "KTBW/NWS"


def test_issue_year_rolls_back_across_new_year():
    ref = dt.datetime(2027, 1, 1, 0, 10, tzinfo=UTC)
    p = parse_header(hdr(issue="3652350"), reference=ref)
    assert p.issued == dt.datetime(2026, 12, 31, 23, 50, tzinfo=UTC)


@pytest.mark.parametrize("bad", ["", "NNNN", "ZCZC-WXR-SVR-12015+0045-3331625-KTBW/NWS-",
                                 "ZCZC-WXR-SVR-012015+0075-3331625-KTBW/NWS-"])
def test_bad_headers(bad):
    with pytest.raises(HeaderError):
        parse_header(bad, reference=NOW)


# ---- locations --------------------------------------------------------------
@pytest.mark.parametrize("a,b,ok", [
    ("012015", "012015", True),
    ("012015", "012027", False),
    ("012000", "012015", True),   # whole state
    ("000000", "048201", True),   # whole US
    ("212015", "012015", True),   # part of county vs whole county
    ("212015", "312015", False),  # different parts
    ("013015", "012015", False),  # different state
])
def test_location_matches(a, b, ok):
    assert location_matches(a, b) is ok
    assert location_matches(b, a) is ok


@pytest.mark.parametrize("code,name", [
    ("012015", "Charlotte County, FL"),
    ("012115", "Sarasota County, FL"),
    ("112015", "Northwest Charlotte County, FL"),
    ("512015", "Central Charlotte County, FL"),
    ("012000", "All of Florida"),
    ("000000", "United States"),
    ("035013", "Doña Ana County, NM"),
    ("072011", "Añasco Municipio, PR"),
    ("012999", "012999"),   # unknown county
    ("075530", "075530"),   # not in the NWS marine list
    ("077836", "Charlotte Harbor and Pine Island Sound"),
    ("077856", "Coastal waters from Bonita Beach to Englewood FL out 20 NM"),
    ("077000", "All Gulf of America marine zones"),
    ("058011", "Glacier Bay"),
    ("177836", "177836"),   # marine zones have no parts
    ("212000", "212000"),   # part of a whole state is not meaningful
    ("bad", "bad"),
])
def test_location_name(code, name):
    assert location_name(code) == name


def test_alert_attributes_carry_names():
    t = tracker(locations=["012015", "012115"])
    a = t.process(msg(hdr(locs=("012015", "012115", "012027"))), NOW).alert.as_dict()
    assert a["location_names"] == ["Charlotte County, FL", "Sarasota County, FL", "DeSoto County, FL"]
    assert a["active_location_names"] == ["Charlotte County, FL", "Sarasota County, FL"]


# ---- tracker ----------------------------------------------------------------
def test_new_warning_is_critical_watch_is_normal():
    t = tracker()
    r = t.process(msg(hdr()), NOW)
    assert (r.kind, r.notify) == (A.NEW, A.CRITICAL)
    r = t.process(msg(hdr(evt="HUA", dur="1200")), NOW)
    assert (r.kind, r.notify) == (A.NEW, A.NORMAL)


def test_repeat_same_header_does_not_notify():
    t = tracker()
    t.process(msg(hdr()), NOW)
    r = t.process(msg(hdr()), NOW)
    assert (r.kind, r.notify) == (A.REPEAT, A.NONE)


def test_clip_arrives_with_complete_phase():
    t = tracker()
    t.process(msg(hdr(), phase="start"), NOW)
    r = t.process(msg(hdr(), phase="complete", clip_url="http://r/c.mp3", clip_duration=30.5), NOW)
    assert r.kind == A.CLIP and r.alert.clip_url == "http://r/c.mp3"
    assert t.process(msg(hdr(), clip_url="http://r/c.mp3"), NOW).kind == A.REPEAT


def test_filters():
    t = tracker()
    assert t.process(msg(hdr(locs=("012027",))), NOW).kind == A.IGNORED          # other county
    assert t.process(msg(hdr(evt="RWT")), NOW).kind == A.IGNORED                  # test, not selected
    assert t.process(msg(hdr(evt="FLW")), NOW).kind == A.IGNORED                  # known, not selected
    assert t.process(msg(hdr(evt="XYW")), NOW).kind == A.NEW                      # unknown → allowed
    t2 = tracker(allow_unknown_events=False)
    assert t2.process(msg(hdr(evt="XYW")), NOW).kind == A.IGNORED


def test_unknown_significance_is_critical():
    t = tracker()
    r = t.process(msg(hdr(evt="XYQ")), NOW)
    assert (r.kind, r.notify) == (A.NEW, A.CRITICAL)


def test_dmo_selected_is_still_a_warning():
    t = tracker()
    assert t.process(msg(hdr(evt="DMO")), NOW).notify == A.CRITICAL


def test_expired_alert_ignored():
    t = tracker()
    assert t.process(msg(hdr(issue="3331500", dur="0015")), NOW).kind == A.IGNORED


def test_schema_versions():
    t = tracker()
    assert t.process({"schema_version": 2, "type": "alert", "header": hdr()}, NOW).kind == A.UNSUPPORTED
    assert t.process({"type": "alert", "header": hdr()}, NOW).kind == A.INVALID
    assert t.process({"schema_version": True, "type": "alert", "header": hdr()}, NOW).kind == A.INVALID
    assert t.process(msg("garbage"), NOW).kind == A.INVALID


# ---- updates ----------------------------------------------------------------
def test_extension_is_update_and_supersedes():
    t = tracker(locations=["012015", "012027"])
    first = t.process(msg(hdr(locs=("012015", "012027"))), NOW).alert
    later = NOW + dt.timedelta(minutes=20)
    r = t.process(msg(hdr(locs=("012015",), issue="3331645", dur="0100")), later)
    assert r.kind == A.UPDATE and r.alert.updates == first.key
    assert r.notify == A.CRITICAL  # default: same as new
    # 012027 only in the first alert stays active until its own expiry
    assert first.active_locations == ["012027"]
    assert {a.key for a in t.active(later)} == {first.key, r.alert.key}
    after_first = dt.datetime(2026, 11, 29, 17, 15, tzinfo=UTC)
    assert [a.key for a in t.active(after_first)] == [r.alert.key]


def test_full_overlap_retires_earlier_alert():
    t = tracker()
    first = t.process(msg(hdr()), NOW).alert
    r = t.process(msg(hdr(issue="3331640", dur="0100")), NOW + dt.timedelta(minutes=15))
    assert r.kind == A.UPDATE and first.superseded_by == r.alert.key
    assert [a.key for a in t.active(NOW + dt.timedelta(minutes=16))] == [r.alert.key]


@pytest.mark.parametrize("change", [{"station": "KMLB/NWS"}, {"evt": "TOR"}, {"org": "CIV"}])
def test_different_station_event_or_originator_is_new(change):
    t = tracker()
    t.process(msg(hdr()), NOW)
    kw = dict(issue="3331640", dur="0100")
    kw.update(change)
    assert t.process(msg(hdr(**kw)), NOW + dt.timedelta(minutes=15)).kind == A.NEW


def test_after_expiry_same_event_is_new():
    t = tracker()
    t.process(msg(hdr()), NOW)
    later = dt.datetime(2026, 11, 29, 17, 20, tzinfo=UTC)
    assert t.process(msg(hdr(issue="3331720", dur="0100")), later).kind == A.NEW


@pytest.mark.parametrize("mode,expected", [(A.UPDATE_SAME, A.CRITICAL), (A.UPDATE_NORMAL, A.NORMAL),
                                           (A.UPDATE_NONE, A.NONE)])
def test_update_modes(mode, expected):
    t = tracker(update_mode=mode)
    t.process(msg(hdr()), NOW)
    assert t.process(msg(hdr(issue="3331640", dur="0100")), NOW + dt.timedelta(minutes=15)).notify == expected


def test_clear_ends_active_alerts_but_keeps_repeats_silent():
    t = tracker()
    t.process(msg(hdr()), NOW)
    t.process(msg(hdr(evt="HUA", dur="1200")), NOW)
    assert t.clear(NOW) == 2
    assert t.active(NOW) == []
    assert t.clear(NOW) == 0
    assert t.process(msg(hdr()), NOW).kind == A.REPEAT
    # a different, later header is a new alert again
    assert t.process(msg(hdr(issue="3331640", dur="0100")), NOW + dt.timedelta(minutes=15)).kind == A.NEW


def test_persistence_round_trip_and_prune():
    t = tracker()
    t.process(msg(hdr()), NOW)
    t2 = tracker()
    t2.load(t.to_dict())
    assert t2.process(msg(hdr()), NOW).kind == A.REPEAT
    assert t2.prune(NOW + dt.timedelta(days=2)) and not t2.alerts


# ---- clip proxy helpers ----------------------------------------------------
from core import clipauth as C  # noqa: E402

SECRET = "ab" * 32
KEY = "e2242318875b8288eb01d9286cb815da08121d12"


def test_clip_token_stable_and_scoped():
    t = C.clip_token(SECRET, "entry1", KEY)
    assert len(t) == C.TOKEN_HEX_LEN and t == C.clip_token(SECRET, "entry1", KEY)
    assert C.token_valid(SECRET, "entry1", KEY, t)
    assert not C.token_valid(SECRET, "entry2", KEY, t)                 # other entry
    assert not C.token_valid(SECRET, "entry1", "0" * 40, t)            # other alert
    assert not C.token_valid("cd" * 32, "entry1", KEY, t)              # other secret
    assert not C.token_valid(SECRET, "entry1", KEY, None)
    assert not C.token_valid(SECRET, "entry1", KEY, t[:-1])


def test_clip_path_matches_view_filename():
    tok = C.clip_token(SECRET, "entry1", KEY)
    path = C.clip_path("entry1", KEY, tok)
    assert path == f"/api/same_alerts/clip/entry1/{KEY}/{tok}.mp3" and "?" not in path
    *_, key, filename = path.split("/")
    assert C.KEY_RE.match(key) and C.TOKEN_FILENAME_RE.match(filename)[1] == tok
    assert C.CLIP_FILENAME_RE.match(f"{KEY}.mp3")[1] == KEY          # legacy form
    assert not C.CLIP_FILENAME_RE.match("../etc.mp3")
    assert not C.TOKEN_FILENAME_RE.match("../etc.mp3")


@pytest.mark.parametrize("header,expected", [
    (None, None), ("", None), ("bytes=0-", (0, 99)), ("bytes=0-1", (0, 1)),
    ("bytes=10-200", (10, 99)), ("bytes=-10", (90, 99)), ("bytes=-500", (0, 99)),
    ("bytes=5-2", None), ("bytes=0-1,5-6", None), ("items=0-1", None), ("bytes=-", None),
])
def test_parse_range(header, expected):
    assert C.parse_range(header, 100) == expected


@pytest.mark.parametrize("header", ["bytes=100-", "bytes=-0"])
def test_parse_range_unsatisfiable(header):
    with pytest.raises(C.RangeNotSatisfiable):
        C.parse_range(header, 100)


# ---- config flow location picker -------------------------------------------
def test_location_label():
    assert location_label("012015") == "Charlotte County, FL (012015)"
    assert location_label("012000") == "All of Florida (012000)"
    assert location_label("075530") == "075530"


def test_location_options_cover_states_and_counties():
    opts = location_options()
    codes = [c for c, _ in opts]
    assert len(codes) == len(set(codes)) == 57 + 3235 + 15 + 755
    fl = codes.index("012000")
    assert codes[fl + 1:fl + 3] == ["012001", "012003"]          # Alachua, Baker follow "All of Florida"
    assert ("012115", "Sarasota County, FL (012115)") in opts
    gulf = codes.index("077000")
    assert opts[gulf] == ("077000", "All Gulf of America marine zones (077000)")
    assert ("077836", "Charlotte Harbor and Pine Island Sound (077836)") in opts
    assert codes.index("077000") > codes.index("056000")             # marine areas after the states


def test_location_options_keep_saved_custom_codes_first():
    opts = location_options(["012015", "112015", "075530", "112015"])
    assert opts[:2] == [("112015", "Northwest Charlotte County, FL (112015)"), ("075530", "075530")]
    assert [c for c, _ in opts].count("012015") == 1
