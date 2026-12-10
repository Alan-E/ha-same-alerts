# Setting up SAME Weather Radio Alerts in Home Assistant

This guide sets up the Home Assistant side: the integration that turns off-air NOAA Weather Radio alerts into entities, the phone notifications, and a dashboard card. Everything here is done in the Home Assistant web interface, except copying files if you install by hand.

> Not a certified weather radio receiver. Keep at least one other way to receive alerts (a weather radio, your phone's Wireless Emergency Alerts).

## Contents

1. [Before you start](#1-before-you-start)
2. [Install the integration](#2-install-the-integration)
3. [Add and configure it](#3-add-and-configure-it)
4. [Check the entities](#4-check-the-entities)
5. [Phone notifications](#5-phone-notifications)
6. [Dashboard card](#6-dashboard-card)
7. [Test it](#7-test-it)
8. [Audio away from home](#8-audio-away-from-home)
9. [Changing settings later](#9-changing-settings-later)
10. [Updating and removing](#10-updating-and-removing)
11. [Troubleshooting](#11-troubleshooting)

---

## 1. Before you start

You need:

- **Home Assistant 2025.6 or later** (the notification blueprint needs **2026.7** or later).
- **A receiver** that publishes alerts to MQTT. The reference receiver is **same-receiver** (separate repo, with its own setup guide: an RTL-SDR dongle on a Linux PC). Set it up first. Any receiver that publishes the [message format](mqtt-schema.md) works.
- **The MQTT integration**, connected to the broker the receiver publishes to. Check **Settings → Devices & services**: you should see **MQTT** there. If you use the **Mosquitto broker** app (add-on), installing it and accepting the discovered MQTT integration sets this up.
- **The Home Assistant Companion app** on each phone or tablet that should get alerts, signed in to your Home Assistant, with notifications allowed.

Quick check that alerts reach Home Assistant: go to **Settings → Devices & services → MQTT → Configure**, under **Listen to a topic** enter `same/#` and click **Start listening**. Within a minute you should see a `same/same/status` message from the receiver (it repeats every 60 seconds). If nothing shows up, fix that first; see [Troubleshooting](#11-troubleshooting).

## 2. Install the integration

### Option A: Marketplace (recommended, Home Assistant 2026.11 or later)

The Marketplace is built into Home Assistant (it replaced HACS in 2026.11). It installs the integration and tells you when a new version is out.

1. Go to **Settings → Marketplace**. The first time, read and accept the warning.
2. In the upper-right corner, select **Add from link**.
3. Under **GitHub link**, enter `Alan-E/ha-same-alerts` and select **Add**. If it asks for the **Type**, choose **Integration** and select **Add** again. If you haven't connected a GitHub account yet, it asks you to do that first.
4. Select **SAME Weather Radio Alerts** in the list, select **Install**, check the version, and select **Install** again.
5. If Home Assistant asks for a restart (a repair under **Settings → System → Repairs** offers to do it), restart. If the setup page opens on its own, you can go straight to the form described in [section 3](#3-add-and-configure-it).

### Option B: by hand

1. Download the repository (on GitHub: **Code → Download ZIP**) and unzip it.
2. Copy the folder `custom_components/same_alerts` into the `custom_components` folder of your Home Assistant configuration folder (the folder that has `configuration.yaml` in it). Create `custom_components` if it doesn't exist. Ways to get at that folder: the **Samba share** app (it shows up as a network drive), the **Studio Code Server** or **File editor** app, or SSH.

   You should end up with `config/custom_components/same_alerts/manifest.json` and the other files next to it.
3. Restart Home Assistant.

## 3. Add and configure it

1. Go to **Settings → Devices & services → Add integration**, search for **SAME Weather Radio Alerts**, and click it.

   If it isn't in the list, the files are in the wrong place or Home Assistant wasn't restarted. If it says MQTT isn't set up, see step 1.
2. Fill in the form:

| Field | What to enter |
|---|---|
| **MQTT topic prefix** | `same` (the receiver's `MQTT_TOPIC_PREFIX`; leave as is unless you changed it). |
| **Receiver ID** | `same` (the receiver's `SAME_RECEIVER_ID`). Entering `+` listens to every receiver on the prefix, but then there are no receiver health entities. |
| **Counties** | Start typing your county or state name, e.g. `Charlotte`, and pick it from the list (`Charlotte County, FL (012015)`). Add every county you want alerts for: where you live, where you work, neighboring counties if you want more warning. Each state also has an **All of …** entry, which matches every alert in that state. |
| **Alert types** | Every alert type, grouped by significance. All are on except the tests (Required Weekly Test, Required Monthly Test, Practice/Demo Warning, and the national tests). Leave them as they are to start. |
| **Accept alert types not in the list** | On (recommended). If NOAA adds a new alert code, you still get it. |
| **Critical notifications for** | Warnings (default). Alerts of the significance levels you pick here go out as critical alerts that sound even when the phone is on silent or Do Not Disturb. Everything else is a normal (time-sensitive) notification. You can add Emergencies or Watches. |
| **Notifications for updates and extensions** | **Same as a new alert** (default, recommended). SAME can't tell an extended warning from a new storm, so an extension is announced as loudly as the original. |

3. Click **Submit**. The integration creates an entry named **SAME Alerts**.

**About county codes.** Alerts name places by 6-digit SAME codes: `0`, then the 2-digit state FIPS code, then the 3-digit county FIPS code (Charlotte County, Florida is `012015`). You don't have to know these, the list does it for you.

**Marine zones** (for boaters and anyone on the water) are in the same list, after the states: search for the water's name, e.g. `Charlotte Harbor`. Marine alerts such as the Special Marine Warning are issued for these zones, not for counties, so add the zones you care about if you want them. Each marine area (e.g. Gulf of America, Lake Michigan) also has an **All … marine zones** entry. Marine warnings count as Warnings, so with the default settings they go out as critical alerts.

One case where you type a code instead (type it and press Enter):

- **Part of a county.** Some large counties are split into parts; the first digit is 1–9 instead of 0 (1 = northwest, 2 = north, 3 = northeast, 4 = west, 5 = central, 6 = east, 7 = southwest, 8 = south, 9 = southeast). You don't need these: the whole-county entry (first digit 0) already matches alerts for any part of that county.

Alerts for the whole United States (`000000`) always match.

## 4. Check the entities

Go to **Settings → Devices & services → SAME Weather Radio Alerts → SAME Alerts**. With the default entry name, the entities are:

| Entity | What it shows |
|---|---|
| `event.same_alerts_alert` | Changes each time an alert for your counties arrives (`new`), is extended (`update`), or its audio is ready (`clip`). Its attributes hold the alert details. This is what the notification automation listens to. |
| `sensor.same_alerts_active_alerts` | How many alerts are in effect. The `alerts` attribute lists them, most severe first. Alerts drop off when they expire. |
| `binary_sensor.same_alerts_warning_active` (and `_watch_active`, `_emergency_active`, `_statement_active`) | On while an alert of that kind is in effect. Handy for automations (turn on a light while a Tornado Warning is in effect). |
| `binary_sensor.same_alerts_receiver` | **Connected** while the receiver is online. |
| `sensor.same_alerts_receiver_audio_level` | The receiver's audio level in dBFS, updated every minute. Attributes include clipping, pipeline restarts and watchdog stalls, and when audio last arrived. |
| `sensor.same_alerts_last_header_received` | When the receiver last decoded an alert, **including** ones you filtered out (like the weekly test). A good way to see the receiver is hearing the station. |
| `select.same_alerts_receiver_gain` | The receiver's tuner gain: **Auto** or a value in dB. Changing it restarts the receiver's radio for a couple of seconds (if an alert is coming in, it waits until the alert ends), and the receiver keeps the new value. Watch the audio level and its clipping attribute after a change. If alert recordings sound noisy, try a fixed value around 40. It's unavailable with receivers older than same-receiver 0.4.0, or if the commands can't reach the receiver (see the bridge note in [Troubleshooting](#11-troubleshooting)). |

If **Receiver** shows **Disconnected** or the audio level is **Unknown**, the receiver's messages aren't arriving: see [Troubleshooting](#11-troubleshooting).

## 5. Phone notifications

The integration doesn't send notifications by itself; a blueprint does. A blueprint is a ready-made automation you fill in.

### Get the blueprint

- **Import**: go to **Settings → Automations & scenes → Blueprints → Import blueprint**, paste
  `https://github.com/Alan-E/ha-same-alerts/blob/main/blueprints/automation/same_alerts/same_alert_notifications.yaml`
  and click **Preview**, then **Import blueprint**.
- **By hand**: copy `blueprints/automation/same_alerts/same_alert_notifications.yaml` from the download into `config/blueprints/automation/same_alerts/` (create the folders), then go to **Developer tools → YAML** and click **Automations** under reload (or restart Home Assistant).

### Create the automation

1. **Settings → Automations & scenes → Blueprints**, click **SAME weather radio alert notifications**.
2. Fill in:
   - **Alert event entity**: `event.same_alerts_alert` (the "Alert" entity of your entry).
   - **Phones**: pick each phone and tablet. These are the `notify` entities the Companion app creates, named after the device. Can be left empty for an Echo-only automation (see below).
   - Open **Settings** (collapsed) for the rest:
     - **Critical alert volume (iOS)**: how loud critical alerts are on iPhone and iPad. Default full volume.
     - **Use the alarm stream for critical alerts (Android)**: on (default), so critical alerts play like an alarm clock in silent mode.
     - **Open when tapped**: the dashboard to open when you tap an alert. Use the path from your browser's address bar after the Home Assistant address, for example `/lovelace/0` or `/dashboard-home/home`. Leave empty to open the app's default page.
     - **Add the audio when the clip is ready**: on (default). See below.
     - **Extra actions**: anything else to do when an alert arrives, like flashing lights or announcing on speakers. Optional.
   - Under **Amazon Echo devices** (optional, needs the **Alexa Devices** integration):
     - **Echo devices**: the Echos that speak alerts out loud. Leave empty for none.
     - **Alert types to speak**: starts with every warning and emergency. Add watches you care about (for example **Tornado Watch**, **Hurricane Watch**); remove anything you don't want spoken.
     - **Areas to speak**: leave empty to speak alerts for every area the integration monitors. To narrow it, type in the 6-digit SAME codes of the areas these Echos should speak for, for example `012015` for Charlotte County, FL. The Echos then speak only when the alert covers one of them. Phones still get alerts for every monitored area.
     - **Sound before non-warnings**: a sound the Echos play before a watch, statement or other non-warning alert (**Bell**, **Chimes**, **Alarm**, or any `soundbank://` address from Amazon's [Alexa Skills Kit Sound Library](https://developer.amazon.com/en-US/docs/alexa/custom-skills/ask-soundlibrary.html)). Default: no sound.
     - **Sound before warnings**: the same for warnings and emergencies, chosen separately. Default: no sound.
     - **Raise the volume for warnings** and **Warning volume** (1–10, default 7): turns the Echos up for warnings and emergencies, then back to their earlier volume once the alert has been spoken (about 15–20 seconds). An Echo already at or above that volume is left alone. Off by default.
     - **Play the station recording**: off (default) = the Echos speak the headline and counties. On = they also play the station's recording when it's ready. See below.
     - **Public address of Home Assistant**: only for the recording. Your Remote UI address, from **Settings → Home Assistant Cloud → Remote access**, for example `https://abcd1234.ui.nabu.casa`.
3. Click **Save** and give it a name.

### What you'll get

- **A new alert**: a notification titled with the alert and when it ends, and the counties and issue time as the text, e.g. title *Tornado Warning until 4:30 PM* (for an alert that ends on another day: *until 11:02 AM tomorrow*, or the weekday, *until Fri 8:00 PM*), text *Tornado Warning for Charlotte County, FL. Issued 3:42 PM by the National Weather Service.* Warnings (or whatever you picked under **Critical notifications for**) are critical: they sound even on silent. Others are time-sensitive (iOS) or high priority (Android).
- **The audio**: a minute or two later, after the station finishes reading the alert, the same notification is replaced quietly with an "Audio ready" version. On iPhone, **press and hold** the notification to play the recording right there (give it a few seconds to load). Tapping it opens your **Open when tapped** dashboard, like the first notification; the dashboard card in section 6 also has a ▶ Listen link. Playing the audio from Android notifications hasn't been tested.
- **An extension or update**: replaces the earlier notification for the same alert.
- **Echo devices** (if set up): the chosen Echos say the headline and counties, for example *Tornado Watch until 8:49 PM, for Charlotte County, Sarasota County*, when the alert arrives. With **Play the station recording** on, they play the station's recording a minute or two later.
- A repeat of the same broadcast (stations repeat alerts) doesn't notify again.

### Different alert types for different Echos

One automation speaks the same alert types, for the same areas, on all its Echos. To give an Echo its own alert types or areas (for example, a bedroom Echo that speaks only Tornado and Hurricane Warnings, or only for your own county), create another automation from the blueprint with **Phones** left empty, pick that Echo and its alert types, and save. Phones are notified only by the automation that lists them, so they still get each alert once. Don't pick the same Echo in two automations, or it speaks the alert twice.

### Playing the recording on Echos

An Echo can't play a file from your home network. Amazon's servers download the recording, so it has to be reachable from the internet at an `https://` address. With **Play the station recording** on, the automation:

1. turns on Home Assistant Cloud's **Remote UI** if it's off,
2. tells the Echos to play the recording through Home Assistant (the link has a long random code in it, like the phone notifications' audio link),
3. turns Remote UI back off once the recording has finished (about the recording's length plus 30 seconds), if it was off before.

This needs a Home Assistant Cloud subscription, and same-receiver 0.4.1 or later: Amazon only plays 48 kbps MP3s at 16, 22.05 or 24 kHz, and from 0.4.1 the receiver saves recordings at 24 kHz. Recordings longer than 4 minutes (Amazon's limit) aren't played; the Echos still say the headline.

### Allow critical alerts on the phone

- **iPhone / iPad**: the Companion app asks for permission to send critical alerts. If you declined, go to the iOS **Settings → Notifications → Home Assistant** and turn on **Critical Alerts**.
- **Android**: critical alerts use the alarm stream, which plays in silent mode. Check that the Home Assistant app's notifications are allowed in Android's settings. Normal alerts go to a notification channel named **SAME alerts**, and the audio follow-up to **SAME alert audio**; both appear in the app's notification settings after the first alert, where you can change their sound.

## 6. Dashboard card

This card lists the alerts in effect (red for Warnings and Emergencies, orange for Watches, blue for the rest), with the counties, issue time and a link to the audio. It hides itself when there are no alerts.

1. Open your dashboard, click the pencil (**Edit dashboard**) at the top right. (If it asks to take control, say yes.)
2. **Add card** → scroll to **Manual** (at the bottom).
3. Replace everything in the box with:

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

4. Click **Save**, then **Done**.

If your entry has a different name, replace `sensor.same_alerts_active_alerts` (twice) with your Active alerts entity.

The card is invisible until an alert is in effect. In edit mode it still shows, so you can move it.

**Receiver health card** (optional): an Entities card with the receiver entities from step 4 shows at a glance that the receiver is online and hearing the station:

```yaml
type: entities
title: Weather radio receiver
entities:
  - entity: binary_sensor.same_alerts_receiver
    name: Receiver
  - entity: sensor.same_alerts_active_alerts
    name: Active alerts
  - type: attribute
    entity: event.same_alerts_alert
    attribute: event
    name: Last alert
  - entity: sensor.same_alerts_receiver_audio_level
    name: Audio level
  - entity: select.same_alerts_receiver_gain
    name: Gain (dB)
  - type: attribute
    entity: sensor.same_alerts_receiver_audio_level
    attribute: pipeline_stalls
    name: Watchdog stalls
  - type: attribute
    entity: sensor.same_alerts_receiver_audio_level
    attribute: last_audio_at
    name: Last audio
    format: relative
  - entity: sensor.same_alerts_last_header_received
    name: Last header received
```

## 7. Test it

Don't wait for a real storm. Two ways to test:

### Wait for the weekly test

NOAA stations broadcast a Required Weekly Test once a week. It's filtered out by default (you don't want a notification every week), but **Last header received** updates when the receiver hears it. That shows the radio side works.

### Send a test alert

`tools/publish_test_alert.py` sends a made-up alert to your broker, exactly as the receiver would. It runs on any computer with Python 3 that can reach the broker.

1. Install Python 3 (python.org; on Windows tick **Add python.exe to PATH** in the installer), then in a terminal:

   ```sh
   pip install paho-mqtt
   ```
2. Save your MQTT password in a text file, e.g. `pw.txt` (just the password, one line). Use the receiver's MQTT login, or create another one the same way.
3. From the downloaded repository folder, send a Severe Thunderstorm **Warning** for one of your counties (use your county's code, shown in brackets in the county list):

   ```sh
   python tools/publish_test_alert.py --host <broker IP> --user same --password-file pw.txt --receiver-id same --event SVR --locations 012015
   ```

   Your phones should get a critical notification within a few seconds, and the dashboard card should appear.
4. A **Watch** (normal notification) for comparison:

   ```sh
   python tools/publish_test_alert.py --host <broker IP> --user same --password-file pw.txt --receiver-id same --event SVA --locations 012015
   ```
5. **Clear the test alerts** so they don't sit on the dashboard for an hour: go to **Developer tools → Actions**, pick **SAME Weather Radio Alerts: Clear alerts**, click **Perform action**. The card disappears and the Warning/Watch sensors turn off.

Delete `pw.txt` when you're done.

The test alerts have no audio, so there's no "Audio ready" follow-up. You'll see that part with the first real alert or weekly test you let through. (To hear the weekly test once: in the entry's **Configure**, turn on **Required Weekly Test** under alert types; turn it off again afterwards.)

**Tell your household** before testing: critical alerts are loud.

## 8. Audio away from home

The integration passes the audio through Home Assistant, so it plays wherever your phone can reach Home Assistant. At home that's always. Away from home it needs remote access to Home Assistant: Home Assistant Cloud (Nabu Casa) with **Remote control** on, or your own setup (reverse proxy, VPN). The alert notification itself always arrives (it goes through Apple's and Google's push services); only the audio needs remote access.

The audio links don't need you to be logged in, so they work from the notification. Each link carries a long random token tied to that one alert. The audio is fetched from the receiver the first time it's played and kept in memory for the 8 most recent alerts.

## 9. Changing settings later

**Settings → Devices & services → SAME Weather Radio Alerts → Configure** changes the counties, alert types and notification settings. The topic prefix and receiver ID can't be changed; delete the entry and add it again for that.

The blueprint settings (phones, volume, tap target) are in the automation: **Settings → Automations & scenes**, click it.

## 10. Updating and removing

**Updating**: with the Marketplace, new versions show up as an update like any other Home Assistant update; install it and restart if asked. By hand, replace the `custom_components/same_alerts` folder with the new one and restart. Copy the blueprint file again if it changed, then reload automations. Alerts in effect are kept across restarts.

**Removing**: delete the automation, delete the entry (**Settings → Devices & services → SAME Weather Radio Alerts →** three dots **→ Delete**), then remove the integration in **Settings → Marketplace** (or delete the `custom_components/same_alerts` folder if you installed by hand), and restart.

## 11. Troubleshooting

**Where to look**: **Settings → System → Logs**. Messages from this integration mention `same_alerts`. For automation problems, open the automation and click **Traces** (top right) to see each run step by step.

| Symptom | What to check |
|---|---|
| `same/#` shows nothing under MQTT → Listen to a topic | The receiver isn't reaching your broker, or the broker isn't the one Home Assistant uses. Check the receiver's log for `MQTT connected`. If Home Assistant gets MQTT through a bridge from another broker, the bridge must include `same/#`. |
| Changing **Receiver gain** does nothing (the receiver's log shows no `gain set to`) | The command isn't reaching the receiver. With a bridge, it must also carry `same/+/set/#` **out** to the receiver's broker, and the bridge's user there must be allowed to write it. |
| Receiver entity shows Disconnected but `same/#` messages arrive | The Receiver ID in the entry doesn't match: the topics are `<prefix>/<receiver ID>/…`. Delete and re-add the entry with the right ID. |
| Alert arrived (check `event.same_alerts_alert` history) but no notification | Open the automation's **Traces**. Check the phones in the automation, and that the phone's Companion app has notifications allowed. If the trace shows the notify step failed, check that **Developer tools → Actions** lists `notify.mobile_app_<device name>` for that phone: the blueprint builds the action name from the device name. |
| No alert in Home Assistant, but the receiver log shows `published` | The alert didn't pass your filters. Check its location codes in the receiver log against your counties, and its type against your alert types. Tests are off by default. |
| Notification arrives but isn't loud on silent | iPhone: allow Critical Alerts (section 5). Android: **Use the alarm stream** must be on, and the alert must be one of the levels under **Critical notifications for**. |
| "Audio ready" never arrives | **Add the audio when the clip is ready** must be on in the automation. The clip comes only after the station finishes the voice message and the receiver saves it; check the receiver log for `published complete … <clip URL>`. |
| Audio won't play; log says `Clip fetch … failed` or the player shows an error 502 | Home Assistant can't reach the receiver's clip server. From a computer on the same network as Home Assistant, open the receiver's `http://<receiver IP>:8765/healthz`. Check the receiver's `SAME_CLIP_BASE_URL` and firewall. |
| Audio won't play; log says `Clip request … rejected` | The link is for an alert Home Assistant no longer knows (alerts are forgotten 24 hours after they expire), or the link was changed. Old notifications' audio stops working after that. |
| Audio plays at home but not away | Remote access to Home Assistant (section 8). |
| Repair notice "SAME receiver sends an unsupported message format" | The receiver is newer than the integration. Update the integration. |
| County list is empty or slow | The list has about 4,000 entries (counties and marine zones) and takes a moment to load on slow devices. Typing a few letters filters it. |
