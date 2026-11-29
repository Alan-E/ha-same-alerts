# ha-same-alerts (private, in development)

Home Assistant integration for off-air NOAA Weather Radio SAME alerts, received over MQTT.

It works with any receiver that publishes the [SAME alert MQTT format](docs/mqtt-schema.md) (schema version 1). The reference receiver is **same-receiver** (separate repo): RTL-SDR → `samedec` → MQTT, with alert audio clips.

## Status

Version 0.1.0: setup, filters, alert tracking and entities are written; not yet tested in a running Home Assistant. Not built yet: audio clips through Home Assistant (so links work away from home), county names, the notification blueprint.

## Install (manual, until HACS)

1. Set up the MQTT integration, connected to the broker your receiver publishes to.
2. Copy `custom_components/same_alerts` into your `config/custom_components/` folder and restart Home Assistant.
3. **Settings → Devices & services → Add integration → SAME Weather Radio Alerts.**

## Setup

- **Topic prefix / Receiver ID**: the receiver publishes on `<prefix>/<receiver ID>/alert` (reference receiver: `same/same/alert`). Receiver ID `+` listens to every receiver on the prefix.
- **Location codes**: 6-digit SAME codes `PSSCCC` (`0` + state FIPS + county FIPS), e.g. `012015`. `SS000` covers a whole state. Alerts for `000000` (whole US) always match.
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

Receiver entities exist only when a specific receiver ID is set. Alerts in effect survive a Home Assistant restart.

## Testing without a radio

`tools/publish_test_alert.py` publishes a valid test alert to your broker:

```sh
pip install paho-mqtt
python tools/publish_test_alert.py --host <broker> --event SVR --locations 012015
```

Not a certified weather radio receiver. Keep at least one other way to receive alerts.
