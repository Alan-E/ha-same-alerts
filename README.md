# ha-same-alerts (private, in development)

Home Assistant integration for off-air NOAA Weather Radio SAME alerts, received over MQTT.

It works with any receiver that publishes the [SAME alert MQTT format](docs/mqtt-schema.md) (schema version 1). The reference receiver is **same-receiver** (separate repo): RTL-SDR → `samedec` → MQTT, with alert audio clips.

## Planned features

- Setup through the UI: MQTT topic prefix, receiver, and your county/FIPS location codes.
- Filter by event type, grouped by significance (Warning / Watch / Emergency / Statement / Test). Tests are off by default. Change filters later without restarting.
- Entities: an event entity per receiver for automations, an active-alerts sensor that clears when alerts expire, binary sensors per significance, receiver health from the optional status topic.
- Alert audio clips linked in notifications and shown in the media browser.
- A notification blueprint: you pick the phones; Watches send a normal push, Warnings a critical alert.
- Repeated broadcasts of the same alert don't notify twice.

## Testing without a radio

`tools/publish_test_alert.py` publishes a valid test alert to your broker:

```sh
pip install paho-mqtt
python tools/publish_test_alert.py --host <broker> --event SVR --locations 012015
```

Not a certified weather radio receiver. Keep at least one other way to receive alerts.
