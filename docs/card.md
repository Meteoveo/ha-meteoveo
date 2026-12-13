# The MeteoVeo card

The integration ships its own Lovelace card. There is nothing extra to
install: when the integration loads, it serves `meteoveo-card.js` and
registers it as a frontend resource, and the card appears in the
**Add card** dialog as **MeteoVeo**.

## What it shows

From top to bottom:

1. **Now** — the town, the current temperature, the condition and a short
   line with humidity and wind. The place is the town of your config entry;
   no weather-station name is ever shown. Under it a detail row: feels-like
   temperature, the UV index with a dot in the WHO colour (green 0–2, yellow
   3–5, orange 6–7, red 8–10, violet 11+) and today's maximum when it is
   higher, sunrise and sunset (from Home Assistant's own `sun.sun`), and the
   dew point. Each item appears only when its source exists — the weather
   entity's attributes first, the integration's sensors as the fallback — so
   an installation without the 0.2.0 sensors shows the row as far as it can.
2. **Next 3 hours** — MeteoVeo's own nowcast in 10-minute steps: a bar per
   step, higher and darker the heavier the rain, a dashed rail where it stays
   dry, and a striped bar where the step is uncertain. One sentence says what
   it means (*Lluvia moderada en ~20 min*, *Lluvia débil hasta las 14:30*,
   *Sin lluvia en las próximas 3 h*) and the small *radar · hace 2 min* tells
   how old the radar run is — it turns amber past 45 minutes and the block
   says *Sin datos recientes del radar* past two hours. Outside the nowcast
   coverage the block is simply not drawn.
3. **AEMET warnings** — one banner per warning, coloured yellow, orange or
   red, with the phenomenon, the headline and its validity: an active warning
   says until when (*hasta las 21:00*, *hasta mañana a las 01:00*), an
   upcoming one — drawn with a dashed edge — from when (*desde mañana a las
   06:00*). Active warnings come first, highest level first; expired ones are
   not shown. Beyond two, a *+N más* link unfolds the rest.
4. **Hourly** — a horizontally scrollable strip: hour, condition, temperature
   and the rain probability when it is at least 10 %. When any visible hour
   has rain in the forecast, each hour also gets its amount in mm and a small
   bar in the same blues as the 3-hour strip (light under 1 mm, mid 1–5 mm,
   deep from 5 mm); a dry window shows no bars at all.
5. **Daily** — one row per day with the condition, rain probability, and the
   min–max temperature as a bar on the week's scale.

The card follows the Home Assistant theme (light and dark) and uses
MeteoVeo's accent colours for rain, warnings and the temperature bars.
Texts are in Spanish, English or Catalan (and Hungarian), chosen from your
Home Assistant language (English otherwise); times use your time zone and
12/24-hour setting.

**Compact mode** (`compact: true`) keeps the "now" header and the
next-3-hours strip — for a small dashboard or a narrow column of a sections
view. Which warnings it still shows is up to you (`compact_warnings`):
`severe` (default — an active orange or red warning), `all` (every active
warning) or `none`.

## Adding the card

**Visual editor.** Add card → MeteoVeo. The weather entity of your first
MeteoVeo config entry is pre-selected; the "rain soon" and warnings sensors of
the same entry are found automatically.

**YAML.** Only `entity` is required:

```yaml
type: custom:meteoveo-card
entity: weather.meteoveo_castellonet_de_la_conquesta
```

All options:

```yaml
type: custom:meteoveo-card
entity: weather.meteoveo_castellonet_de_la_conquesta   # required, a MeteoVeo weather entity
rain_entity: binary_sensor.meteoveo_castellonet_de_la_conquesta_rain_in_the_next_hour   # optional override
warnings_entity: sensor.meteoveo_castellonet_de_la_conquesta_weather_warnings       # optional override
show_next_hour: true     # the 3-hour rain strip
next_hour_when: always   # or `rain`: keep the block for windows that have rain in them
show_warnings: true      # the AEMET banners
show_hourly: true
show_daily: true
show_details: true       # feels like, UV, sunrise/sunset, dew point
show_precipitation: true # mm bars in the hourly strip
compact: false           # header + next 3 hours only
hourly_count: 24         # 3–48 hours in the strip; the row scrolls sideways
daily_count: 7           # 1–14 days in the list
```

| Option | Default | Meaning |
|---|---|---|
| `entity` | — | The `weather.*` entity of a MeteoVeo config entry. |
| `rain_entity` | found by device | The entry's `binary_sensor` "rain soon" sensor, if you want to point at a different one. |
| `warnings_entity` | found by device | The entry's warnings `sensor`. |
| `show_next_hour` | `true` | Show the next-3-hours rain strip. |
| `next_hour_when` | `always` | `always` = the block is there whatever the next three hours hold, `rain` = only when some ten-minute step in the window is wet (a "maybe" counts). A dry window then leaves no trace on the card, the way the mm bars already behave. |
| `show_warnings` | `true` | Show the AEMET warning banners when a warning is active or upcoming. |
| `show_hourly` | `true` | Show the hourly strip. |
| `show_daily` | `true` | Show the daily list. |
| `show_details` | `true` | Show the detail row under the header (feels like, UV, sun, dew point). |
| `show_precipitation` | `true` | Show the mm bars in the hourly strip when the window has rain. |
| `show_radar` | `true` | The radar loop — the last hour of radar and the next hour's nowcast around your place (the integration's `image` entity). Not shown in compact mode. |
| `compact` | `false` | Header and the next-3-hours strip only. |
| `compact_warnings` | `severe` | In compact mode: `severe` = active orange and red warnings, `all` = every active warning, `none` = no warnings. |
| `attribution` | `compact` | The grey source line at the bottom: `compact` = one line (`Datos: AEMET · MeteoVeo`) that opens the full notice when you tap it, `full` = the whole notice written out, `off` = no line on the card. |
| `hourly_count` | `24` | Hours in the strip. MeteoVeo sends 48; the row scrolls sideways, so a high number costs height nowhere. |
| `daily_count` | `7` | Days in the list (the free level provides 7). |

In a **sections** view the card takes the full width by default and can be
narrowed to half.

### The hourly row

The row holds more hours than the card is wide, so it scrolls sideways:
swipe on a touchscreen, scroll sideways on a trackpad, or use the two
chevrons next to the "Hourly" label — they appear only while there is
something to scroll to. The fading edge marks the direction there is more
in, and where you leave the row is where it stays: a refresh every few
minutes does not pull it back to "now".

### Updates

The card is served with `Cache-Control: no-cache` from the integration's own
URL, so your browser keeps a copy but asks each time whether it is still the
current one. An update that only touches the card therefore arrives on a
browser reload, with no Home Assistant restart — and a restart cannot show you
a stale card either, because the address carries the file's fingerprint.

### The source line

Naming the data sources is a licence obligation, not decoration, so the full
notice is never actually gone: whichever position `attribution` is in — `off`
included — the card's own configuration panel shows it in full at the bottom,
and Home Assistant keeps it in the weather entity's `attribution` attribute,
where the convention puts it. What the option changes is how much of it the
card itself prints.

### The 24-hour radar on a dashboard

With MeteoVeo Plus the integration also has a **Radar playback** camera
entity. Put it on a dashboard with the **Picture entity** card (entity:
`camera.meteoveo_<town>_radar_playback`, `camera_view: live`), and two
entities next to it — a plain **Entity** or **Tile** card does — set what it
shows:

| Entity | Options | What changes |
|---|---|---|
| **Radar window** | 1, 3, 6, 12 or 24 hours | How far back the loop reaches. |
| **Radar area** | *Around the town* (about 175 km, the free view), *Region* (about 350 km) or *Peninsula and Balearics* | How wide the picture is. |

There is **no Canary Islands area**: our radar field measures nothing there,
so the widest view is the peninsula with the Balearics. Everything else —
the forecast, the next hour, the warnings — works in the Canaries as
anywhere else.

The wide views show observed frames only, so they have fewer of them than
the local one (the peninsula over 24 hours is about a dozen) and play
faster. The loop is re-rendered when the window or the area changes and
whenever a new radar run arrives, so it is not instant like a live camera: a
few seconds is normal. The MeteoVeo card itself keeps showing the one-hour
local loop; the camera is for a bigger view.

## Styling the card

The card takes its colours and fonts from your theme. To change more — a
bolder temperature, a bigger name, the chance of rain as a badge — it has
supported ways in that survive the card's redraws (since 0.3.10; before that,
the card dropped card-mod's styles the first time it redrew).

**CSS variables.** Set them on the card with
[card-mod](https://github.com/thomasloven/lovelace-card-mod), or in a theme to
change every MeteoVeo card at once. A variable you do not set leaves the card
exactly as it was.

| Variable | Default | What it changes |
|---|---|---|
| `--meteoveo-name-font-size` | `15px` | The name at the top |
| `--meteoveo-name-font-weight` | `600` | The name at the top |
| `--meteoveo-temperature-font-size` | `44px` | The large temperature |
| `--meteoveo-temperature-font-weight` | `300` | The large temperature |
| `--meteoveo-probability-color` | the card's rain blue | The chance of rain, in the hourly row and the daily list |
| `--meteoveo-probability-background` | none | The chance of rain: a colour here makes it a badge |
| `--meteoveo-probability-padding-inline` | `0px` | The room left and right inside the badge, e.g. `7px` (the column widens to match) |
| `--meteoveo-probability-padding-block` | `0px` | The room above and below inside the badge, e.g. `2px` |
| `--meteoveo-probability-border-radius` | `999px` (round) | The badge's corners |

Give each padding one length with a unit (`7px`); anything else (`7`, `4px 8px`)
counts as no padding. An hour or a day without a chance shown (it is shown from
10 %) gets no badge.

With card-mod, on one card:

```yaml
type: custom:meteoveo-card
entity: weather.meteoveo_castellonet_de_la_conquesta
card_mod:
  style: |
    :host {
      --meteoveo-name-font-size: 22px;
      --meteoveo-name-font-weight: 700;
      --meteoveo-temperature-font-weight: 600;
      --meteoveo-probability-color: white;
      --meteoveo-probability-background: #2f92c6;
      --meteoveo-probability-padding-inline: 7px;
      --meteoveo-probability-padding-block: 2px;
    }
```

In a theme, for every MeteoVeo card and without card-mod (theme keys are
written without the leading `--`):

```yaml
my_theme:
  meteoveo-temperature-font-weight: 600
  meteoveo-probability-color: white
  meteoveo-probability-background: "#2f92c6"
  meteoveo-probability-padding-inline: 7px
  meteoveo-probability-padding-block: 2px
```

**`::part` names**, for anything the variables do not cover: `name`,
`temperature`, `probability` (a shown chance of rain, in the hourly row and the
daily list), `hourly-probability` and `daily-probability`. A `::part` rule
reaches the card only from the place it is written:

- in the card's own `card_mod`: `:host::part(temperature) { font-family: serif; }`
- in the `card_mod` of a stack around it:
  `meteoveo-card::part(temperature) { font-family: serif; }`

A stylesheet of the page itself does not reach it: Home Assistant puts the card
several shadow roots deep.

**card-mod rules on the card's own elements** work too (`.temp { … }`), but
those class names are internal and may change from one version to the next;
the variables and the part names are the ones that stay.

## Where the data comes from

The card reads only the integration's entities: the weather entity (current
conditions, and the hourly and daily forecasts over the `weather/subscribe_forecast`
websocket subscription), the "rain soon" binary sensor (the 10-minute steps and
their age), the warnings sensor, and — when they exist — the feels-like, dew
point, UV index and UV maximum sensors of the same device; sunrise and sunset
come from Home Assistant's `sun.sun`. It makes no network requests of its own,
and it loads no code from the internet — it works on an offline Home Assistant.

## Troubleshooting

- **"Añade la integración MeteoVeo y elige su entidad «weather»."** — the
  `entity` in the card's YAML does not exist. Pick it again in the editor.
- **"Sin datos de MeteoVeo ahora mismo"** — the weather entity is
  `unavailable`; see [troubleshooting](troubleshooting.md).
- **No "Next 3 hours" block** — the place is outside the radar nowcast coverage
  (the binary sensor is `unavailable`), or `show_next_hour` is off.
- **Card not in the picker after an update** — reload the browser page
  (the file is cached by the browser, not by Home Assistant).

## Developing the card

The card is one plain ES module, `custom_components/meteoveo/frontend/meteoveo-card.js`,
with no build step. `tools/card-preview/index.html` renders it with a mocked
`hass` in several states (open it in a browser from a local web server, or
with Chrome's `--allow-file-access-from-files`; `?theme=dark`, `?lang=en`).
The pure helpers (steps → sentence) are tested with
`node --test tools/card-preview/card.test.mjs`, and the card's definition
against a registry that Home Assistant replaces after the card loaded with
`node --test tools/card-preview/registry.test.mjs`. Two browser checks borrow
Playwright and a third-party file (see the head of each script):
`tools/card-preview/styling.check.mjs` runs the styling hooks against the real
card-mod, and `tools/card-preview/registry.check.mjs` runs the definition
against Home Assistant's real registry polyfill.
