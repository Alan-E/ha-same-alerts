# SAME alert MQTT message format — schema version 1

This is the contract between a SAME receiver and the ha-same-alerts Home Assistant integration. Any receiver that publishes these messages works with the integration: the reference receiver (`same-receiver`), a multimon-ng or dsame script, a soundcard on a weather radio, or anything else.

The receiver publishes **every** header it decodes. Filtering by county and event is the integration's job.

## Topics

`<prefix>` defaults to `same`. `<receiver_id>` is a short id, lowercase letters, digits and `_` only, unique per receiver (e.g. `same`, `garage_radio`).

| Topic | Required | Retained | QoS | Payload |
|---|---|---|---|---|
| `<prefix>/<receiver_id>/alert` | **yes** | no | 1 | Alert JSON (below) |
| `<prefix>/<receiver_id>/availability` | no | yes | 1 | `online` or `offline` (plain text; use as MQTT last will) |
| `<prefix>/<receiver_id>/status` | no | yes | 0 or 1 | Status JSON (below) |
| `<prefix>/<receiver_id>/set/gain` | no | no | 1 | Command **to** the receiver: `auto` or a gain in dB (plain text). Published by the integration; see [Commands](#commands-optional) |

Alert messages must **not** be retained: a retained alert would be re-delivered as new every time the integration reconnects.

## Alert message

### Minimal (enough for the integration)

```json
{"schema_version": 1, "type": "alert", "header": "ZCZC-WXR-SVR-012015-012027+0045-3331625-KTBW/NWS-"}
```

The integration parses the header itself for anything not supplied.

### Fields

| Field | Type | Required | Meaning |
|---|---|---|---|
| `schema_version` | int | **yes** | `1` |
| `type` | string | **yes** | `"alert"` |
| `header` | string | **yes** | The decoded SAME header, from `ZCZC` to the final `-`, exactly as received |
| `phase` | string | no | `"start"` (header decoded, message audio still playing) or `"complete"` (end-of-message received). Missing = `"complete"` |
| `alert_id` | string | no | Id for this reception; links a `start` and its `complete`. Unique per reception, not per alert |
| `header_hash` | string | no | SHA-1 hex of `header` |
| `received` | string | no | ISO 8601 UTC time the header was decoded. Missing = time the integration received the message |
| `originator_code` | string | no | 3-letter originator (`WXR`, `EAS`, `CIV`, `PEP`) |
| `originator` | string | no | Readable originator |
| `event_code` | string | no | 3-letter event code (`SVR`, `TOR`, `HUW`, `RWT`, …) |
| `event` | string | no | Readable event name |
| `significance` | string | no | `T` test, `S` statement, `E` emergency, `A` watch, `W` warning, `""` unknown |
| `significance_level` | int or null | no | `0` test, `1` statement, `2` emergency, `3` watch, `4` warning, `5` unknown |
| `locations` | list of strings | no | 6-digit `PSSCCC` location codes from the header |
| `issued` | string or null | no | ISO 8601 UTC issue time |
| `expires` | string or null | no | ISO 8601 UTC purge time (issue time + valid period) |
| `national` | bool | no | Recognised national-level message |
| `receiver_id` | string | no | Same as in the topic |
| `frequency_mhz` | number | no | Receiver frequency |
| `clip_url` | string or null | no | `http(s)` URL of the message audio (MP3), reachable from Home Assistant. Usually only on `complete` |
| `clip_duration` | number or null | no | Clip length in seconds |

Fields the integration doesn't know are ignored, so receivers may add their own.

### Rules

- **Alert identity.** Messages with the same `header` are the same alert. A repeated header (the same transmission heard again) updates the existing alert and never notifies a second time. See [Integration behaviour](#integration-behaviour) for how different headers are matched as updates.
- **start / complete.** A receiver may send only `complete`, or only one message with no `phase`. If it sends both, `start` lets the integration notify without waiting for the message audio to end; `complete` adds `clip_url`.
- **Location codes.** `P` = county subdivision (`0` = whole county), `SS` = state FIPS, `CCC` = county FIPS. `000000` = whole US; `SS000` = whole state.
- **Times** are UTC with an offset (`+00:00` or `Z`).

### Full example (reference receiver, `phase: complete`)

```json
{
  "schema_version": 1,
  "type": "alert",
  "phase": "complete",
  "alert_id": "20261129T163914Z-b8974dff",
  "header": "ZCZC-WXR-SVR-012015-012027+0045-3331625-KTBW/NWS-",
  "header_hash": "b8974dffbe47576d941abfd659d2da7430a5f450",
  "originator_code": "WXR",
  "originator": "National Weather Service",
  "event_code": "SVR",
  "event": "Severe Thunderstorm Warning",
  "significance": "W",
  "significance_level": 4,
  "locations": ["012015", "012027"],
  "issued": "2026-11-29T16:25:00+00:00",
  "expires": "2026-11-29T17:15:00+00:00",
  "national": false,
  "received": "2026-11-29T16:39:14.683682+00:00",
  "receiver_id": "same",
  "frequency_mhz": 162.4,
  "clip_url": "http://192.168.1.20:8765/clips/20261129T163914Z-b8974dff.mp3",
  "clip_duration": 8.4
}
```

## Status message (optional)

Retained JSON describing receiver health. All fields optional except `schema_version`.

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | int | `1` |
| `receiver_id` | string | |
| `version` | string | Receiver software version |
| `frequency_mhz` | number | |
| `source` | string | e.g. `rtl_fm`, `soundcard`, `file` |
| `gain` | string | Tuner gain or `auto` |
| `gain_options` | list of strings or null | Gains the receiver accepts on `set/gain`, e.g. `["auto", "0.0", …, "49.6"]`. When present, `gain` is one of them. Leave it out if the receiver doesn't take gain commands |
| `audio_level_dbfs` | number or null | Recent audio RMS level |
| `audio_clipping_pct` | number or null | Share of recent samples at full scale |
| `last_header` | string or null | Most recent decoded header |
| `last_header_at` | string or null | ISO 8601 UTC |
| `last_eom_at` | string or null | ISO 8601 UTC, last end-of-message |
| `pipeline_restarts` | int | Decoder restarts since start |
| `pipeline_stalls` | int | Restarts caused by the receiver's no-audio watchdog (optional) |
| `last_audio_at` | string or null | ISO 8601 UTC, last time audio reached the decoder (optional) |
| `uptime_s` | int | |
| `updated` | string | ISO 8601 UTC time of this status |

## Commands (optional)

A receiver that lists `gain_options` in its status accepts a new gain on `<prefix>/<receiver_id>/set/gain`: one of the `gain_options` values as plain text, QoS 1, not retained. The receiver applies it, keeps it across restarts, and publishes its status with the new `gain` to confirm. The integration shows this as the **Receiver gain** select.

## Integration behaviour

This section describes what the integration does with the messages. Receivers don't need to do anything for it, and it doesn't change the message format.

### Updates (extensions, re-issues)

SAME has no tracking number, so nothing in a header says "this extends the earlier warning". An extension arrives as a new header with a new issue time and usually a new valid period. On its own, the integration can't tell an extended warning from a second, separate warning for the same area.

A new alert (a header not seen before) is treated as an **update** of an earlier alert when all of these hold:

1. Same `originator_code`, `event_code` and station (the 8-character field after the issue time in the header).
2. The earlier alert is still active: its expiry time hasn't passed.
3. They share at least one location code, after both have passed the user's location and event filters. A whole-state code (`PSS000`) overlaps every county in that state, and `000000` overlaps everything.

When it matches:

- The new alert supersedes the earlier one for the locations they share, with the new expiry time.
- Locations only in the earlier alert stay active until the earlier alert's own expiry.
- The alert carries `updates: <earlier alert id>`, and its notification is worded as an update, e.g. "Severe Thunderstorm Warning updated — now until 5:15 PM".
- If several earlier alerts match, the most recently issued one is used.

### Update notifications setting

The user chooses how updates notify:

| Option | Effect |
|---|---|
| **Same as new** (default) | Notify exactly as for a new alert of that significance (Warning = critical, Watch = normal) |
| **Normal** | Always a normal, non-critical notification |
| **None** | Update the entities silently |

The default is "same as new" because an apparent update may really be a second storm. Users who find that noisy can lower it.

## Versioning

- `schema_version` is an integer.
- Adding optional fields does **not** change the version.
- Removing or renaming a field, changing a field's type or meaning, or adding a required field **does** bump it.
- The integration accepts versions it supports. For a higher version it logs a warning and raises a repair issue instead of guessing.
