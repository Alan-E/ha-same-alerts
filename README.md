# ha-same-alerts (in development)

Home Assistant integration for off-air NOAA Weather Radio SAME alerts, received over MQTT.

It works with any receiver that publishes the [SAME alert MQTT format](docs/mqtt-schema.md) (schema version 1). The reference receiver is **same-receiver** (separate repo): RTL-SDR → `samedec` → MQTT, with alert audio clips.

**New here? Follow the step-by-step [setup guide](docs/setup.md)**: install, counties, phone notifications, dashboard card, testing and troubleshooting. The receiver has its own setup guide in the same-receiver repo. Both guides (receiver and Home Assistant) are also in one printable PDF: [docs/SAME-Setup-Guides.pdf](docs/SAME-Setup-Guides.pdf). The sections below are reference.

## Status

Version 0.2.5: alert tracking and filters, county and marine zone names, phone notification blueprint, audio clips through Home Assistant, dashboard card. Running at home on a live receiver; first real off-air alerts decoded (December 2026).

## Install

**Marketplace** (Home Assistant 2026.11+, formerly HACS): **Settings → Marketplace → Add from link** → `Alan-E/ha-same-alerts` (type **Integration**) → open it → **Install**. Restart if asked.

**Manual:** copy `custom_components/same_alerts` into your `config/custom_components/` folder and restart Home Assistant.

Then (the MQTT integration must be set up and connected to the broker your receiver publishes to): **Settings → Devices & services → Add integration → SAME Weather Radio Alerts.**

## Setup

- **Topic prefix / Receiver ID**: the receiver publishes on `<prefix>/<receiver ID>/alert` (reference receiver: `same/same/alert`). Receiver ID `+` listens to every receiver on the prefix.
- **Location codes**: 6-digit SAME codes `PSSCCC` (`0` + state FIPS + county FIPS), e.g. `012015`. `SS000` covers a whole state. Marine zones use the NWS marine area numbers (`0` + area + zone, e.g. GMZ836 = `077836`); they're in the list by name. Alerts for `000000` (whole US) always match.
- **Alert types**: every known SAME event code, grouped by significance. Tests (RWT, RMT, DMO, NPT, NAT, NST) are off by default. DMO is a Practice/Demo *Warning*, so it is filtered by code, not by significance.
- **Accept alert types not in the list** (default on): unknown codes are judged by their significance letter; unknown significance counts as a Warning.
- **Critical notifications for** (default Warnings): which significance levels the event entity marks `notify: critical`. Others are `normal`.
- **Notifications for updates**: see [Integration behaviour](docs/mqtt-schema.md#integration-behaviour). Default: same as a new alert.

Everything except the topic can be changed later under **Configure**.

## Entities

| Entity | What it does |
|---|---|
| `event.<name>_alert` | Fires `new`, `update` or `clip` (audio clip ready) for each alert that passes your filters. Attributes: `headline`, `event`, `event_code`, `significance`, `notify` (`critical` / `normal` / `none`), `expires`, `active_locations`, `clip_url`, `header`, `updates`, and more |
| `sensor.<name>_active_alerts` | Number of alerts in effect; `alerts` attribute lists them, most severe first. Clears as alerts expire |
| `binary_sensor.<name>_warning_active` (also watch, emergency, statement) | On while an alert of that significance is in effect |
| `binary_sensor.<name>_receiver` | Receiver online/offline (from the availability topic) |
| `sensor.<name>_receiver_audio_level` | Receiver audio level (dBFS) and clipping, from the status topic |
| `sensor.<name>_last_header_received` | When the receiver last decoded a header |
| `select.<name>_receiver_gain` | The receiver's tuner gain (`auto` or dB). Changing it restarts the receiver's radio. Unavailable if the receiver doesn't take gain commands (same-receiver 0.4.0 and later do) |

Receiver entities exist only when a specific receiver ID is set. Alerts in effect survive a Home Assistant restart.

## Actions

| Action | What it does |
|---|---|
| `same_alerts.clear_alerts` | Ends every active alert now (after a test or a false alarm). Optional `config_entry_id` limits it to one entry. Returns `{"cleared": n}`. The same broadcast heard again stays silent; a new or extended alert notifies as usual |

## Phone notifications (blueprint)

`blueprints/automation/same_alerts/same_alert_notifications.yaml` (HA 2026.7+). Import it from its GitHub URL, or copy it to `<config>/blueprints/automation/same_alerts/`, then create an automation from it.

- Pick the Alert event entity and one or more Companion app phones (`notify` entities of the Mobile App integration).
- Alerts the integration marks `critical` (Warnings by default) are critical alerts: iOS `interruption-level: critical` with a volume setting, Android alarm stream. Other alerts are time-sensitive (iOS) / high priority (Android).
- Updates and extensions notify according to the integration's update setting. They replace the earlier notification for the same alert (same `tag`).
- **Open when tapped**: a dashboard path or URL to open when any alert notification is tapped (empty = the app's default page).
- When the clip is saved, the notification is replaced quietly with the audio: on iPhone, press and hold it to play the audio inside the notification (attached lazily, so nothing is downloaded until you open it). A **Listen** button is included too. With integration 0.2.0+ the audio is served through Home Assistant (see *Audio clips* below), so it plays wherever the app can reach Home Assistant.
- Optional extra actions (lights, speakers) run after a notifying alert; the variable `alert` holds the event attributes.
- **Amazon Echo devices** (optional, Alexa Devices integration): chosen Echos speak the headline and counties for the alert types you pick (all warnings and emergencies by default), optionally only for some of your monitored areas. An optional sound (for example a bell) plays first, chosen separately for warnings and for everything else. Optionally, the Echos are turned up for warnings (to 7 by default) and back down afterward. With **Play the station recording** on, they also play the station's recording when it's ready. Amazon downloads it over the internet (the Echo's audio tag needs a public HTTPS address), so the automation turns Home Assistant Cloud's Remote UI on while it plays if it was off, then off again. Needs a Home Assistant Cloud subscription, your Remote UI address, and same-receiver 0.4.1+ (24 kHz recordings). Recordings over 4 minutes aren't played. **Phones** can be left empty, so an extra automation can give another Echo its own alert types without notifying the phones twice.

## Audio clips

The receiver's `clip_url` usually only works on the home network. The integration serves each clip through Home Assistant at `clip_proxy_url` (`/api/same_alerts/clip/<entry>/<alert>/<token>.mp3`; the token is in the path because the iOS app encodes `?` into the path when it downloads an attachment; the older `?token=` form still works), fetched from the receiver on first play and cached in memory (8 clips). The token is an HMAC of the entry and alert with a per-entry secret kept in the entry's storage, so links keep working across restarts until the alert is forgotten (24 h after it expires). Only `audio/*` responses up to 10 MB are passed through; byte ranges are supported.

## Dashboard card

A markdown card that lists active alerts (red for Warnings/Emergencies, orange for Watches, blue otherwise) and hides itself when there are none:

```yaml
type: markdown
title: NOAA Weather Radio
content: >-
  {%- set alerts = state_attr('sensor.same_alerts_active_alerts', 'alerts') or [] -%}
  {%- for a in alerts %}
  <ha-alert alert-type="{{ {'Warning':'error','Emergency':'error','Watch':'warning'}.get(a.significance,'info') }}" title="{{ a.headline }}">{{ (a.location_names | default(a.locations)) | join(', ') }} · issued {{ as_timestamp(a.issued) | timestamp_custom('%-I:%M %p') }}{% set audio = a.clip_proxy_url or a.clip_url %}{% if audio %} · <a href="{{ audio }}" target="_blank">▶ Listen</a>{% endif %}</ha-alert>
  {% endfor %}
visibility:
  - condition: numeric_state
    entity: sensor.same_alerts_active_alerts
    above: 0
```

## Testing without a radio

`tools/publish_test_alert.py` publishes a valid test alert to your broker:

```sh
pip install paho-mqtt
python tools/publish_test_alert.py --host <broker> --event SVR --locations 012015
```

Not a certified weather radio receiver. Keep at least one other way to receive alerts.

## License

MIT, see [LICENSE](LICENSE). Event code tables follow the sameplace crate of [sameold](https://github.com/cbs228/sameold) (MIT/Apache-2.0); county names are from the US Census Bureau and marine zone names from the National Weather Service (both public domain).
