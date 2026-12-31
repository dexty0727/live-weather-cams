# Live Weather Cams

Type a place, tap the map, or use your location to see:

- **Live webcams nearby:** a swipeable carousel, each image labelled with its distance and age.
- **Current weather:** temperature, feels-like, humidity, wind and gusts, precipitation, snow on the ground, visibility, cloud cover.
- **Next 24 hours and 7 days:** temperatures, chance of rain, and sunrise/sunset.
- **Air quality and UV:** US AQI with its health category, PM2.5, UV index.
- **Plain-language tips:** e.g. "Rain likely around 15:00 (70%)", "Freezing: wear a warm coat", "UV high: use sunscreen".
- **Rain radar map:** the latest radar frame over the map. Tap anywhere to check that spot.
- **Saved places:** star a place to keep live summary cards for it; recent searches are remembered too.
- **Units and dark mode:** °C/°F, km/h/mph, mm/in; dark mode follows the phone setting.
- **Share:** send a link to any place.
- **Installable:** works as a phone app (PWA install or Android APK) and opens offline with your last report.
- **Server edition only:** airport station reports (METAR), camera AI (Claude reads rain, snow, fog from each image), a cross-source agreement score, and an **Insights** tab with coverage, latency and confusion-matrix analytics plus CSV export.

| Phone (server edition, demo data) | Phone (standalone web/Android edition) |
|---|---|
| ![Phone](docs/mobile-now.png) | ![Standalone](docs/mobile-standalone.png) |

## Two editions, one codebase

| | **Standalone** (website on GitHub Pages + Android APK) | **Server** (Python FastAPI) |
|---|---|---|
| Hosting | Free static hosting; no server | Any container host |
| Weather, forecast, air quality, radar | ✅ from the phone, directly to Open-Meteo / RainViewer | ✅ |
| Webcams | ✅ with a Windy key (baked in at build time or entered in Settings) | ✅ |
| Airport stations (METAR) | ❌ (aviationweather.gov blocks browser calls) | ✅ |
| Camera AI + agreement score | ❌ (would expose an API key) | ✅ |
| Insights / analytics log | ❌ | ✅ SQLite + CSV export |

The frontend chooses automatically: if `/api/health` answers it uses the server, otherwise it calls the public APIs itself (`frontend/config.js`, `engine: "auto" | "server" | "direct"`).

## Get it on your phone

- **Web link:** once the repository is on GitHub, every push to `main` deploys `https://<user>.github.io/live-weather-cams/` (`.github/workflows/pages.yml`). On Android Chrome, open **Settings → Install app** or the browser menu → *Add to Home screen*. On iPhone Safari, use Share → *Add to Home Screen*.
- **APK:** every push builds `LiveWeatherCams.apk` and attaches it to the **latest** release (`.github/workflows/android.yml`). Download it on the phone, open it, and allow installing from your browser when asked.
- **Build locally:** `npm install && npm run android:apk` (needs JDK 21 and the Android SDK). The output is `android/app/build/outputs/apk/debug/app-debug.apk`.

## Quick start (server edition)

```bash
make install          # creates .venv and installs dependencies
make demo             # http://localhost:8000 with built-in sample data, no keys needed
make test             # 38 Python tests (offline)
npm install && npm run e2e   # browser test of the standalone edition with mocked APIs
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
| Weather numbers + 24 h / 7-day forecast | Open-Meteo Forecast | no (non-commercial) | 15-min model data, cached 10 min | Commercial use needs their paid plan |
| Air quality + UV | Open-Meteo Air Quality | no | hourly, cached 10 min | |
| Rain radar | RainViewer | no | ~10 min frames | Free tier serves radar up to zoom 7 |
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
frontend/            index.html, styles.css, js/{app,engine,util}.js, PWA manifest + service worker, vendored Leaflet
scripts/             build_static.py (standalone edition -> dist/), android_assets.js (icons + splash)
android/             Capacitor Android project (wraps dist/ into an APK)
.github/workflows/   pages.yml (website), android.yml (APK release), tests.yml
tests/               38 Python tests + tests/e2e/direct_mode.js (browser test, all APIs mocked)
```

## Limits to know

- **Coverage is uneven.** Webcams cluster in Europe, North America, Japan, ski areas and coastlines. Expect "no camera" for much of Africa, Central Asia and rural areas. The app says so instead of showing a far-away camera without warning.
- **Cameras can't measure.** Temperature, wind and humidity always come from the weather model and stations, never from the image.
- **Night, glare and raindrops on the lens** reduce AI accuracy. Watch `share_unusable_or_unknown` and the per-class recall.
- **Windy image links expire**, so the webcam cache is kept at 5 minutes. The free tier also limits image size and request volume. See `TODO_FOR_YOU.md`.
