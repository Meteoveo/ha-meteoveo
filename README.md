# MeteoVeo — Home Assistant integration

[MeteoVeo](https://www.meteoveo.com) forecasts for your home in Spain — the
hourly and daily forecast, **rain in the next hour** from radar nowcasting,
and the official weather warnings — in Home Assistant. **No weather station
needed.** If you do have one, the integration can also share its readings
with MeteoVeo and bring station-specific extras back.

<p align="center">
  <img src="https://raw.githubusercontent.com/Meteoveo/ha-meteoveo/main/docs/images/card-light.png" alt="The MeteoVeo card, light theme: conditions now, the next three hours of rain in ten-minute steps, the radar loop, the hourly strip and the daily list" width="360">
  &nbsp;
  <img src="https://raw.githubusercontent.com/Meteoveo/ha-meteoveo/main/docs/images/card-dark.png" alt="The same card in a dark theme" width="360">
</p>

> **In the HACS default list since 24 October 2026** — install it from the HACS
> search, see [Installation](#installation). The integration is young: things may
> still change between releases.

The integration ships its own brand icons in `custom_components/meteoveo/brand/`.
Since Home Assistant 2026.3.0 that is the supported route for custom
integrations — the `home-assistant/brands` repository no longer accepts them.

## Documentation

- [Setup guide](https://github.com/Meteoveo/ha-meteoveo/blob/main/docs/setup.md) — creating an account or signing in, the place, an optional station
- [Measurements](https://github.com/Meteoveo/ha-meteoveo/blob/main/docs/measurements.md) — what each station field expects, units, pitfalls
- [Rain probability](https://github.com/Meteoveo/ha-meteoveo/blob/main/docs/probability.md) — what the daily percentage means, and why it is not AEMET's
- [Reciprocity](https://github.com/Meteoveo/ha-meteoveo/blob/main/docs/reciprocity.md) — what a station that stops reporting loses (and what it never loses)
- [Troubleshooting](https://github.com/Meteoveo/ha-meteoveo/blob/main/docs/troubleshooting.md) — errors and what they mean

## Installation

### HACS (recommended)

1. Open **HACS** and search for **MeteoVeo**, or use this button:

   [![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Meteoveo&repository=ha-meteoveo&category=integration)

2. **Download**, then restart Home Assistant.
3. Add the integration:

   [![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=meteoveo)

If MeteoVeo does not show up in the HACS search yet, add it as a custom
repository: HACS → ⋮ → **Custom repositories** → add
`https://github.com/meteoveo/ha-meteoveo`, category **Integration**.

**Updating.** Home Assistant loads a custom integration's Python code once, at
start, so a HACS update of the integration itself needs one restart — that is
Home Assistant, not MeteoVeo. The card is different: it is served revalidated,
so when an update only changes the card, reloading the browser is enough.

### Manually

1. Copy `custom_components/meteoveo` into your Home Assistant
   `config/custom_components/` directory
2. Restart Home Assistant

## Setup

**Settings → Devices & Services → Add Integration → MeteoVeo**, then pick one:

| Option | For whom | What you enter |
|---|---|---|
| **Create a free MeteoVeo account** | Everyone new to MeteoVeo | Email, password (at least 8 characters), accept the terms; then the code we email you |
| **I already have an account** | MeteoVeo app or web users | Email and password |
| **I have a station ID and key (advanced)** | Stations already set up on meteoveo.com | Station ID and key — the 0.1.x setup, unchanged |

<p align="center">
  <img src="https://raw.githubusercontent.com/Meteoveo/ha-meteoveo/main/docs/images/setup-menu.png" alt="Adding MeteoVeo: create an account, sign in, or use a station key" width="380">
  &nbsp;
  <img src="https://raw.githubusercontent.com/Meteoveo/ha-meteoveo/main/docs/images/setup-account.png" alt="Creating a MeteoVeo account inside Home Assistant: email, password, terms, optional newsletter" width="380">
</p>

The first two continue with:

1. **The place** — your Home Assistant home is preselected; drag the pin to
   change it. MeteoVeo covers Spain, including the Balearic and Canary
   Islands, Ceuta and Melilla. The place is stored rounded to about 100 m
   (0.001°; your exact home is never sent). Entries set up before 0.3.8 had
   about 1 km; if Home Assistant's home lies within that same square, the
   place is refined to it once, automatically.
2. **"Do you have a weather station in Home Assistant?"** — answer no and
   you are done. Answer yes to give it a name and sensor height and to map
   its entities (every field optional); readings are then uploaded once a
   minute.

Everything is checked while you are still on the screen. Signing up needs no
browser. The terms of use are at
[meteoveo.com/legal/terminos](https://www.meteoveo.com/legal/terminos), the
privacy policy at
[meteoveo.com/legal/privacidad](https://www.meteoveo.com/legal/privacidad);
marketing email is a separate box, off unless you tick it.

**Created your account with Google, Apple or a passkey?** It has no password
yet. Set one in the MeteoVeo app (**Account → Password**), then sign in here.

### What is stored

Your password and your account session are **not** stored. After setup Home
Assistant keeps a restricted **integration key** that can read the forecast
for that one place — it cannot sign in, change the account or make
purchases. It is stored with your email address (to prefill the sign-in if
the key is ever revoked) and the rounded place. With a station, the station's
upload key is stored as well.

## What you get

**For everyone** — one device, named “MeteoVeo <town>” (you can rename it):

<p align="center">
  <img src="https://raw.githubusercontent.com/Meteoveo/ha-meteoveo/main/docs/images/entities.png" alt="The MeteoVeo device in Home Assistant: the weather entity, the rain sensors (start, end, minutes to rain, intensity now), UV, dew point, feels like, the warning sensors by level, the radar image and the new-warning event" width="560">
</p>

| Entity | Meaning |
|---|---|
| `weather.meteoveo_<town>` | Current conditions, hourly forecast (48 h) and daily forecast (7 days). The daily rain probability is MeteoVeo's own figure, not AEMET's — see [probability](https://github.com/Meteoveo/ha-meteoveo/blob/main/docs/probability.md). Attribution to the data sources is in the entity's attributes. When one of your own MeteoVeo stations gives the conditions now (as in the MeteoVeo app), `own_station` names it and `own_station_silent` says whether it has stopped reporting (then the public data stands in). The forecast is refreshed as often as MeteoVeo asks — between 1 and 15 minutes, every 5 minutes if it does not say. |
| `binary_sensor.meteoveo_<town>_rain_in_the_next_hour` | On when rain is expected within 60 minutes. Attributes: `rain_now`, `starts_at`, `ends_at`, `issued_at`, `age_minutes`, and `steps` — ten-minute steps with `band` (`none`, `light`, `moderate`, `heavy`), `source` (`radar` or `model`) and `uncertain`. Unavailable outside nowcast coverage. |
| `sensor.meteoveo_<town>_rain_start` / `_rain_end` | When the next rain starts / when the current rain stops (timestamps). |
| `sensor.meteoveo_<town>_weather_warnings` | Number of active official warnings; `highest_level` (`none`, `yellow`, `orange`, `red`) and the `warnings` list as attributes — each warning with its AEMET level, phenomenon, probability band, headline and validity. If the service says nothing about warnings at all, this is `unknown` rather than `0`: not knowing is not the same as there being none. |
| `binary_sensor.meteoveo_<town>_yellow_warning` / `_orange_warning` / `_red_warning` | On while an official warning of that level is in force (started, not expired). |
| `sensor.meteoveo_<town>_next_warning` | When the next warning that has not started yet begins. |
| `event.meteoveo_<town>_new_warning` | Fires once for every new warning; the event type is the level, and the level, phenomenon, probability, headline and validity are attributes. Warnings already known at start-up do not fire again. |
| `event.meteoveo_<town>_new_warning_by_phenomenon` | The same new warnings, with the **phenomenon** as the event type — so the trigger picker offers *Rain*, *Thunderstorms*, *Wind*, *Snow*, *Heat*, *Cold*, *Coastal events*, *Fog*, *Snowmelt*, *Avalanches* and *Dust* by name. A code we do not know fires as *Other*, with the raw code in the `phenomenon` attribute. |
| `binary_sensor.meteoveo_<town>_rain_warning` / `_thunderstorm_warning` / `_wind_warning` / … | On while an official warning for that **phenomenon** is in force, at any level. One appears the first time your place gets a warning for that phenomenon, and stays afterwards — so you get the two or three that actually happen where you live, not eleven that never turn on. Attributes: `phenomenon` (the AEMET code), `phenomenon_name`, `highest_level` and the `warnings` themselves. |
| `sensor.meteoveo_<town>_minutes_until_rain` | Minutes until it rains — `0` while raining, unknown when none is expected. A number, so a *numeric state* trigger works without templates. |
| `sensor.meteoveo_<town>_rain_intensity_now` | `none`, `light`, `moderate` or `heavy`, from the nowcast step covering now. |
| `sensor.meteoveo_<town>_feels_like` / `_dew_point` | Apparent temperature of the current hour; dew point from the current temperature and humidity. |
| `sensor.meteoveo_<town>_uv_index` / `_uv_index_today_max` | UV index of the current hour, and today's maximum. |

### Plus — and what a station unlocks

MeteoVeo Plus is the paid level of the MeteoVeo app and website. **A weather
station that reports through this integration at least every 10 minutes gives
the account Plus for as long as it reports** — no subscription needed. A
subscription gives the same level. Either way, Home Assistant shows it in the
**Level** sensor (`free` / `plus`).

What Plus adds, and where you see it:

| Plus feature | In Home Assistant | In the MeteoVeo app and on the web |
|---|---|---|
| Lightning nearby — strikes within 15, 30 and 50 km, the nearest one and its bearing | **Lightning nearby** and **Nearest lightning** entities (they appear when the level is `plus`) | Lightning alerts as notifications |
| Radar playback up to 24 hours back, over a wider area | **Radar playback** camera, with a **Radar window** of 1, 3, 6, 12 or 24 hours and a **Radar area** of *Around the town*, *Region* or *Peninsula and Balearics* (they appear when the level is `plus`). The one-hour loop around the town — the last hour and the next hour's nowcast — stays free for everyone as the **Radar** image. | Radar, satellite and cloud playback up to 24 hours back |
| The day's summary in a sentence or two | — | Yes |
| More saved places, with warnings for each | — | Yes |
| Switching between places on the home screen and the widget | — | Yes |
| Fire alert — a possible fire near your places, 1–30 km | — | Yes |
<!-- Add only once FORECAST_MAP_AUDIENCE=premium on the server (ADR-0620 D5/D8):
| Animated 24-hour forecast map — temperature, rain, clouds and storms hour by hour | — | Yes |
-->

Everything else on this page — the forecast, the next hour's rain, the
warnings, the one-hour radar loop, the card and the blueprints — is free and
does not depend on the level. A station set up with a station key only (the
advanced option) has no account behind it, so its level is not shown.

**With a station**, additionally:

- **Best forecast model** for your station, with its error and bias. Until
  there is enough history it says `collecting` and counts down the days; if
  the station stays silent for 12 hours it says `paused`.
- **Sensor problem** — on when the service flags something about your
  station, with the individual findings as an attribute.
- **Accepted uploads** and **Last upload**, so a silent failure is visible.
- **Station extras remaining** — see below.

Station readings you choose to upload:

| Measurement | Units accepted |
|---|---|
| Temperature | °C, °F |
| Humidity | % |
| Pressure (station level, not sea level) | hPa, mbar, inHg |
| Wind speed | m/s, km/h, mph |
| Wind gust | m/s, km/h, mph |
| Wind direction | degrees |
| Daily rainfall (accumulated since midnight) | mm, in |
| Solar radiation | W/m² |

Conversion is automatic. A reading that is `unknown`, `unavailable` or
physically impossible is **left out** rather than sent as zero.

### The card

The integration includes a dashboard card — no separate download, no
resource to add. Edit a dashboard → **Add card** → search **MeteoVeo**. It
shows the conditions now, the next hour's rain, the hourly strip and the
daily list, in your theme's light or dark colours. Options and YAML:
[docs/card.md](https://github.com/Meteoveo/ha-meteoveo/blob/main/docs/card.md).
Fonts and the rain-chance badge can be restyled with CSS variables, `::part`
names or card-mod —
[Styling the card](https://github.com/Meteoveo/ha-meteoveo/blob/main/docs/card.md#styling-the-card).

**Reload the browser once after installing.** The card is registered into the
page when the page loads, so a tab that was already open does not have it yet
— and a Home Assistant restart does not reload that tab either. Press
Ctrl+Shift+R (Cmd+Shift+R on a Mac); in the companion app, **Settings →
Companion app → Reset frontend cache**. Until then the card is missing from
the picker, which looks like a failed install but is not one.

With Plus, a **Radar playback** camera entity gives the same loop over 1–24
hours — see
[docs/card.md](https://github.com/Meteoveo/ha-meteoveo/blob/main/docs/card.md#the-24-hour-radar-on-a-dashboard).

### The home display on a wall tablet

MeteoVeo Plus includes a full-screen **home display**: the time, what is
measured now, the next hour's rain, a moving radar and official warnings,
dimmed at night — made to be read from across the room. It is a web page, so
it does not need this integration, and it fits a wall tablet or a dashboard
view.

A dashboard shows web pages inside a frame, and your MeteoVeo sign-in does not
reach a page in a frame. For that, create a **personal display link**:

1. Open the home display signed in with your Plus account — in a browser at
   [www.meteoveo.com/pantalla](https://www.meteoveo.com/pantalla) (or, from
   version 1.0, in the Android app) — and open its settings.
2. Under **Link for another display**, give the link a name (for example
   *Home Assistant*) and create it. **Copy it now**: for security, it is shown
   only once.
3. In Home Assistant: edit a dashboard → **Add card** → **Webpage**, and paste
   the link as the URL. For a wall tablet, put the card on its own view in
   *Panel* mode, so it fills the screen.

The link opens the display for one place and nothing else — not your account,
not other places. Treat it like a password: anyone who has it sees that
display. You can turn a link off at any time from the same settings, and it
only works while your account has Plus.

**Have a weather station connected to MeteoVeo?** Its public page can be
shared as a display too (**Share as a display** on your station's page). That
link shows your station's own measurements, needs no account or Plus to view,
and works in a Webpage card as well.

### Blueprints

Six ready-made automations, imported with one click:

| Blueprint | What it does | Import |
|---|---|---|
| **Rain in the next minutes** | Runs your actions when rain is expected within the minutes you choose (10–120, default 30) — close the awning, shut the skylight, bring in the laundry, pause the irrigation. Fires once per rain spell. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMeteoveo%2Fha-meteoveo%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmeteoveo%2Frain_soon.yaml) |
| **Rain has stopped** | Runs your actions once the rain is over and the sensor has stayed dry for the minutes you choose — reopen the awning, resume the irrigation. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMeteoveo%2Fha-meteoveo%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmeteoveo%2Frain_stopped.yaml) |
| **Frost tomorrow** | Every evening checks tomorrow's minimum in the forecast and runs your actions at or below your threshold (default 2 °C); the minimum is available as `{{ low }}`. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMeteoveo%2Fha-meteoveo%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmeteoveo%2Ffrost_tomorrow.yaml) |
| **Voice assistant answers** | Ask Assist — with Home Assistant's own local assistant — *"¿Va a llover hoy?"*, *"¿Cuándo va a llover?"*, *"¿Hay avisos?"*, *"¿Qué tiempo hará mañana?"* (also in English and Catalan) and get the answer from MeteoVeo: rain now or coming and until when, the next rainy day, warnings with their validity, tomorrow's forecast. Pick only your MeteoVeo weather entity. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMeteoveo%2Fha-meteoveo%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmeteoveo%2Fvoice_assistant.yaml) |
| **AEMET weather warning** | Runs your actions when an official warning reaches yellow, orange or red at your place; the warning text is available as `{{ headline }}`. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMeteoveo%2Fha-meteoveo%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmeteoveo%2Faemet_warning.yaml) |
| **A weather warning appeared** | Runs your actions the moment AEMET issues a new official warning for your place, filtered by level *and* by phenomenon (wind only, rain only, thunderstorms only — several at once, or all of them). Fires on every new warning, so the second orange warning of the day runs too; AEMET's own `{{ level }}`, `{{ phenomenon_name }}`, `{{ headline }}`, `{{ probability }}`, `{{ onset }}` and `{{ expires }}` are available to your actions. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMeteoveo%2Fha-meteoveo%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmeteoveo%2Fwarning_appeared.yaml) |

## Why a station owner would use this

Most consumer weather-station gateways — the Fine Offset family, sold as
Ecowitt, Ambient Weather, Froggit, Sainlogic, GARNI and others — have exactly
**one** "customized upload" slot. If Home Assistant already occupies it, there
is no room for a second service. This integration removes the conflict: the
device keeps talking to Home Assistant, and Home Assistant forwards to
MeteoVeo. It also covers hardware that cannot upload to a custom server at
all (Davis, Netatmo, La Crosse, AcuRite).

## A station that stops reporting

The forecast is **always** available, station or not. What a station that
goes silent for **12 hours** pauses are the extras computed from its own
readings — today the best-model verdict. The first readings that arrive
restore them immediately. You are emailed after 1, 6 and 12 hours of
silence, and **Station extras remaining** counts down the margin so an
automation can warn you first:

```yaml
automation:
  - alias: Warn before the MeteoVeo station extras pause
    trigger:
      - platform: numeric_state
        entity_id: sensor.<your_station>_station_extras_remaining
        below: 3
    action:
      - action: notify.persistent_notification
        data:
          message: "The station has not reported for a while."
```

## Requirements

- Home Assistant 2024.12 or newer
- A place in Spain (mainland, Balearic or Canary Islands, Ceuta, Melilla)
- A weather station is **optional**

## Options

**Settings → Devices & Services → MeteoVeo → Configure**:

- **Change the place** — the forecast moves; entity IDs stay.
- **Station measurements** — which entity feeds which measurement (station
  entries). Clearing every measurement is allowed; uploads simply stop.
- **Add a weather station** — for an account entry set up without one. Sign
  in again (a key already issued cannot be attached to a station afterwards,
  so a new one is issued), name the station, give the sensor height and map
  the measurements. The place, the entity IDs and the history stay.
- **My station in Home Assistant** — account entries. If one of your own
  MeteoVeo stations is in the same municipality as the place, the conditions
  now come from it, as in the MeteoVeo app. Pick which one (with several), or
  none for the public data only; *Automatic* follows the app. The forecast
  itself does not change.
- **Delete my MeteoVeo account** — see below.

## If MeteoVeo asks you to sign in again

Home Assistant shows a repair notification when the integration key is no
longer accepted (for example after you removed the connection elsewhere).
Sign in with the same account; the place, the station and the entity IDs are
kept. If the station was deleted from your account in the meantime, it is
taken off the entry (with its entities) and the forecast carries on; connect a
station again under **Add a weather station**. Station-key entries ask for the
new station key instead.

## Removal

**Settings → Devices & Services → MeteoVeo → ⋮ → Delete.** This removes the
entities, stops uploads and revokes the integration key. Your MeteoVeo
account, any station and its readings stay.

If you installed manually, also delete `config/custom_components/meteoveo`.

## Deleting your MeteoVeo account

**Configure → Delete my MeteoVeo account.** Type your email, your password,
and your email once more to confirm. This **cannot be undone**: the account,
profile, photos, and your stations' names and keys are deleted, and every
Home Assistant connection to the account stops (the integration removes
itself and leaves a notification). Readings already sent stay, anonymously.
**An App Store or Google Play subscription is not cancelled by this** —
cancel it in the store. An account without a password is deleted in the
MeteoVeo app instead.

## Troubleshooting

| Symptom | Cause |
|---|---|
| *"Email or password not accepted"* | Wrong password — or the account was created with Google, Apple or a passkey and has no password yet. |
| *"MeteoVeo has no forecast there"* | The pin is outside Spain, the Balearic or Canary Islands, Ceuta or Melilla. |
| *"The station ID or key was not accepted"* | Wrong credentials, or a new key was generated and invalidated this one. |
| *"Could not reach MeteoVeo"* | The service could not be contacted. Nothing needs changing; try again shortly. |
| Rain entities are unavailable | The place is outside radar nowcast coverage. The forecast still works. |
| Lightning or radar-playback entities are missing | The account is on the free level — see the **Level** sensor. A station that reports every 10 minutes, or a subscription, turns them on. |
| No Canaries option in **Radar area** | There is none: our radar field measures nothing over the Canary Islands, so the widest view is the peninsula with the Balearics. Every other entity works there as anywhere. |
| Uploads accepted stays at 0 | No measurement is mapped, or every mapped entity is unavailable. |

Debug logging:

```yaml
logger:
  logs:
    custom_components.meteoveo: debug
```

Passwords, keys and tokens are excluded from log output, and diagnostics
downloads redact them along with your email and coordinates.

## Privacy and security

See [SECURITY.md](SECURITY.md). In short: all requests use TLS; the password
is never stored; the stored integration key reads the forecast for one place
and nothing else; a station credential is limited to that one station.

## Development

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements-test.txt
.venv/bin/python scripts/audit.py   # pre-publication check
.venv/bin/python -m pytest -q
```

## License

MIT
