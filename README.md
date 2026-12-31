# Live Weather Cams

Type a place, or click anywhere on the map, and the app shows:

- **What it looks like right now:** the nearest public webcam snapshots, each labelled with its distance and how old the image is.
- **What the instruments say:** temperature, feels-like, precipitation, snowfall, snow depth, wind, cloud cover and visibility from a weather model, plus nearby airport station reports (METAR).
- **Whether the sources agree:** a combined headline ("Snowing, -6 °C") with an **agreement score** showing how many sources back it.
- **Optional camera AI:** Claude looks at each snapshot and labels rain, snow, fog, wet roads and day/night.
- **An analytics tab:** camera coverage, response time, image age, and confusion matrices showing how often the camera AI agrees with stations and the weather model. CSV export included.

![Live view](docs/london.png)
![Analytics](docs/analytics.png)

> The screenshots use **demo mode** (generated images, sample values). The map tiles are blank only because the build sandbox had no internet access.

## Quick start

```bash
make install          # creates .venv and installs dependencies
make demo             # http://localhost:8000 with built-in sample data, no keys needed
make test             # 35 tests, all offline
```

Switch to real data:

```bash
cp .env.example .env  # set DEMO_MODE=false, add WINDY_API_KEY (see TODO_FOR_YOU.md)
make live
```

Camera AI (optional): set `VISION_ENABLED=true` and sign in to Claude:
`ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`

## Data sources

| What | Source | Key? | Refresh | Notes |
|---|---|---|---|---|
| Place search | Open-Meteo Geocoding | no | cached 24 h | |
| Weather numbers | Open-Meteo Forecast | no (non-commercial) | 15-min model data, cached 10 min | Commercial use needs their paid plan |
| Ground truth | aviationweather.gov METAR | no | stations report every 30-60 min | Airports only, so coverage is patchy |
| Webcams | Windy Webcams API v3 | **yes, free** | cached 5 min | Image links expire; you must show attribution |
| Camera AI | Claude (vision + structured output) | **yes** | cached 30 min per image | Off by default |

The app doesn't scrape any site. Every source is an official API, and each webcam image links back to its provider.

## How a request flows

```
/api/conditions?q=Zermatt
  -> geocode (Open-Meteo)                                   cached 24 h
  -> run in parallel:  weather (Open-Meteo)                 cached 10 min
                       METAR stations within 75 km          cached 15 min
                       webcams within 25 km (Windy)         cached 5 min
  -> camera AI on the 2 nearest cameras (optional)          cached 30 min per image
  -> consensus: weighted vote on none / rain / snow -> headline + agreement score
  -> log to SQLite (requests + observations) -> JSON -> UI
```

If one source fails, the report still returns and lists the failure under `warnings`.

### Consensus weights (in `app/consensus.py`, tune them against your own data)

| Source | Weight |
|---|---|
| Airport station (METAR) | 1.5 × e^(−distance/50 km), halved if the report is older than 90 min |
| Weather model | 1.0 |
| Camera AI | confidence × e^(−distance/25 km) × e^(−image age/60 min), or 0 if the image is unusable |

**Agreement** = combined weight of the sources that back the winning label ÷ combined weight of all sources.
Example from the London demo: model says rain (1.0), two stations say rain (≈1.4 and ≈0.9), one camera says dry (≈0.5), another says rain (≈0.8). Agreement ≈ 88%.

## Analytics you get

Every report is logged to `data/observations.sqlite`:

- `requests`: one row per lookup (place, cameras found, nearest camera in km, model label, station label, consensus, agreement, response time).
- `observations`: one row per camera shown (distance, image age, AI label and confidence, model label, station label).

The **Analytics tab** and `make report` show:

- **Coverage:** share of lookups with a camera within 10, 25 and 50 km, and the share with none.
- **Response time:** median (p50), p95 and max.
- **Image freshness:** median and p95 image age, and the share of images older than 60 min.
- **Confusion matrices** with per-class precision, recall and F1:
  - camera AI vs station
  - camera AI vs weather model
  - weather model vs station

To build a history without waiting for users, run the collector over `data/watchlist.csv`:

```bash
python -m app.collector --interval 900          # every 15 min
python -m app.collector --no-vision             # skip the AI to save cost
```

Download `/api/export/requests.csv` and `/api/export/observations.csv` to analyse in pandas or Excel.

## Estimated cost of the camera AI

These are rough estimates. Measure your real numbers from `response.usage`.

- One Windy preview image (about 400×224) is roughly 120 input tokens. With the instructions, a call is about 500 input tokens, plus about 300-500 output and thinking tokens at `effort=low`.
- On `claude-opus-5-6` ($4 input / $20 output per million tokens) that is about **$0.01 per image**.
- Example: 1,000 lookups/day × 2 images × 50% cache hits ≈ 1,000 images/day ≈ **$10/day**.
- To lower it: use fewer images (`VISION_MAX_CAMERAS`), a longer cache (`TTL_VISION`), or a cheaper model (`VISION_MODEL`, e.g. `claude-haiku-5-5` at $0.10 / $0.50 per million tokens). Check accuracy in the Analytics tab before you switch.
- `claude-opus-5-6` requires your Anthropic organisation to allow 30-day data retention. Under zero data retention, use `claude-opus-5-5`.
- The request sets `fallbacks: "default"`: if the model declines an image, the API retries it on a fallback model.

## Project layout

```
app/
  main.py            FastAPI routes + static frontend
  service.py         builds a Report: parallel fetch, cache, consensus, logging
  consensus.py       weighted vote + agreement score
  analytics.py       coverage / latency / confusion matrices (also a CLI)
  storage.py         SQLite schema + writes
  collector.py       scheduled pre-collection for a watchlist
  providers/         geocoding, weather, metar, webcams (Windy), vision (Claude), demo
  demo/fixtures.json sample places for demo mode
frontend/            index.html, app.js, styles.css, vendored Leaflet (no build step)
tests/               35 offline tests (respx-mocked HTTP, fake Claude client)
```

## Limits to know

- **Coverage is uneven.** Webcams cluster in Europe, North America, Japan, ski areas and coastlines. Expect "no camera" for much of Africa, Central Asia and rural areas. The app says so instead of showing a far-away camera without warning.
- **Cameras can't measure.** Temperature, wind and humidity always come from the weather model and stations, never from the image.
- **Night, glare and raindrops on the lens** reduce AI accuracy. Watch `share_unusable_or_unknown` and the per-class recall.
- **Windy image links expire**, so the webcam cache is kept at 5 minutes. The free tier also limits image size and request volume. See `TODO_FOR_YOU.md`.
