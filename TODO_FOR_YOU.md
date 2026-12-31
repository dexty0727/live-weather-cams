# What's left for you

Everything else is built and tested. These steps need your accounts or decisions. Each takes a few minutes.

## 1. Get a Windy Webcams API key (needed for live cameras, ~5 min)
1. Sign in at https://api.windy.com/keys and create a **Webcams API** key (free tier).
2. Read the terms (https://api.windy.com/webcams/terms). The free tier has limits on image size, request volume and how long image links stay valid. The UI already shows "Webcams provided by windy.com" and a link to the source next to each image.
3. Put it in `.env`: `WINDY_API_KEY=...` and `DEMO_MODE=false`.
4. Check it works: `make live`, then open http://localhost:8000/?q=Zermatt. You should see real cameras.
   - **If no images show:** the API's field names may differ on your plan. Run
     `curl -H "x-windy-api-key: $WINDY_API_KEY" "https://api.windy.com/webcams/api/v3/webcams?nearby=46.02,7.75,25&include=images,location,player,urls&limit=2"`,
     look at the JSON, and adjust `parse_windy()` in `app/providers/webcams.py`. Saving that JSON as `tests/fixtures/windy.json` keeps the tests realistic.

## 2. Decide on the camera AI (optional)
- To turn it on: `VISION_ENABLED=true` in `.env`, then sign in:
  `ant auth login   # or set ANTHROPIC_API_KEY`
  (Install the CLI if needed: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)
- Choose the model. The default is `claude-opus-5-6` (about $0.01 per image, needs 30-day data retention on your org). `claude-haiku-5-5` is much cheaper. Compare them in the Analytics tab after a day of `python -m app.collector`.

## 3. Licensing check before going public
- **Open-Meteo** is free for **non-commercial** use only. Commercial apps need their API plan (https://open-meteo.com/en/pricing).
- **OpenStreetMap tiles** (the map background) are fine for light use. For real traffic, switch to a tile provider (MapTiler, Stadia, etc.) in `frontend/app.js` → `L.tileLayer(...)`.
- **aviationweather.gov** is a free US government service. Keep request volume modest (the cache already does this).

## 4. Deploy (when ready)
- `docker build -t live-weather-cams . && docker run -p 8000:8000 --env-file .env live-weather-cams`
- Any container host works (Render, Fly.io, Railway, Cloud Run). Mount a volume at `/app/data` to keep the SQLite log.
- For more than one server: swap `TTLCache` for Redis and SQLite for Postgres. Both sit behind small interfaces (`app/cache.py`, `app/storage.py`).

## 5. Ideas for the next version
- More webcam sources: US state 511 traffic cameras, national-park cams, YouTube Live (embed only). Add a class with a `nearby()` method next to `WindyWebcams`.
- A forecast strip (next 12 h) from the same Open-Meteo call.
- Tune the consensus weights from your logged data, e.g. fit a logistic regression of METAR label ~ model + camera signals.
