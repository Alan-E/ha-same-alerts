#!/usr/bin/env python3
"""Publish a test SAME alert to MQTT in the ha-same-alerts schema (version 1).

Tests the integration without a radio. Builds a valid SAME header with
the current UTC issue time.

Examples:
  publish_test_alert.py --host 192.168.1.10 --user same --password-file pw.txt \
      --event SVR --locations 012015 012027
  publish_test_alert.py --host localhost --event HUA --minimal
  publish_test_alert.py --host localhost --event TOR --phases start complete \
      --clip-url http://receiver:8765/clips/test.mp3

Requires paho-mqtt 2.x (pip install paho-mqtt).
"""
import argparse
import datetime
import hashlib
import json
import sys
import time

import paho.mqtt.client as mqtt

SCHEMA_VERSION = 1


def build_header(org, event, locations, duration, station, issued):
    jjjhhmm = "%03d%02d%02d" % (issued.timetuple().tm_yday, issued.hour, issued.minute)
    return "ZCZC-%s-%s-%s+%s-%s-%s-" % (org, event, "-".join(locations), duration, jjjhhmm, station)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", required=True)
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--user")
    ap.add_argument("--password-file", help="file holding the MQTT password")
    ap.add_argument("--prefix", default="same")
    ap.add_argument("--receiver-id", default="test")
    ap.add_argument("--org", default="WXR", help="originator code (default WXR)")
    ap.add_argument("--event", default="RWT", help="3-letter event code (default RWT)")
    ap.add_argument("--locations", nargs="+", default=["012015"], help="PSSCCC codes")
    ap.add_argument("--duration", default="0100", help="valid period HHMM (default 0100)")
    ap.add_argument("--station", default="KTST/NWS", help="8-char station id (default KTST/NWS)")
    ap.add_argument("--clip-url", help="clip_url for the complete phase")
    ap.add_argument("--phases", nargs="+", choices=["start", "complete"], default=["complete"])
    ap.add_argument("--minimal", action="store_true",
                    help="send only schema_version, type and header")
    ap.add_argument("--schema-version", type=int, default=SCHEMA_VERSION,
                    help="override to test version handling")
    args = ap.parse_args()

    if len(args.station) != 8 or len(args.event) != 3 or len(args.duration) != 4:
        sys.exit("station must be 8 chars, event 3, duration 4 (HHMM)")
    for loc in args.locations:
        if len(loc) != 6 or not loc.isdigit():
            sys.exit("location %r must be 6 digits (PSSCCC)" % loc)

    now = datetime.datetime.now(tz=datetime.timezone.utc).replace(second=0, microsecond=0)
    header = build_header(args.org, args.event, args.locations, args.duration, args.station, now)
    header_hash = hashlib.sha1(header.encode()).hexdigest()
    alert_id = now.strftime("%Y%m%dT%H%M%SZ") + "-" + header_hash[:8]

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="same-test-%d" % time.time())
    if args.user:
        password = open(args.password_file).read().strip() if args.password_file else None
        client.username_pw_set(args.user, password)
    client.connect(args.host, args.port, keepalive=30)
    client.loop_start()
    topic = "%s/%s/alert" % (args.prefix, args.receiver_id)

    for phase in args.phases:
        if args.minimal:
            payload = {"schema_version": args.schema_version, "type": "alert", "header": header}
        else:
            payload = {
                "schema_version": args.schema_version,
                "type": "alert",
                "phase": phase,
                "alert_id": alert_id,
                "header": header,
                "header_hash": header_hash,
                "originator_code": args.org,
                "event_code": args.event,
                "locations": args.locations,
                "received": datetime.datetime.now(tz=datetime.timezone.utc).isoformat(),
                "receiver_id": args.receiver_id,
                "clip_url": args.clip_url if phase == "complete" else None,
            }
        info = client.publish(topic, json.dumps(payload), qos=1, retain=False)
        info.wait_for_publish(timeout=10)
        print("%s %s -> %s" % ("published" if info.is_published() else "FAILED", phase, topic))
        print("  " + json.dumps(payload))
        if phase == "start" and "complete" in args.phases:
            time.sleep(2)

    client.loop_stop()
    client.disconnect()


if __name__ == "__main__":
    main()
