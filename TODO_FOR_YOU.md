# What's left for you

Everything else is built and tested. These steps need your accounts or decisions.

## 1. Put it on GitHub (gives you the web link and the APK)
1. Create the repository when Claude offers it (or ask Claude to push to an existing one). For free GitHub Pages it must be **public**, unless your GitHub plan includes Pages for private repositories.
2. After the first push, open the repository's **Actions** tab:
   - **Deploy web app to GitHub Pages** publishes `https://<your-user>.github.io/live-weather-cams/`.
     If it fails at "configure-pages", go to **Settings → Pages → Source: GitHub Actions** and re-run it.
   - **Build Android APK** attaches `LiveWeatherCams.apk` to the **latest** release (Releases on the repo's right-hand side).
3. On your phone, open the web link and use *Install app* / *Add to Home screen*, **or** download the APK from the release and open it (allow "install unknown apps" for your browser).

## 2. Webcams: Windy key (~5 min)
1. Create a free **Webcams API** key at https://api.windy.com/keys and read the terms (https://api.windy.com/webcams/terms).
2. Pick one:
   - **Only for you:** paste it in the app under **Settings → Live webcams**. It stays on your phone.
   - **For everyone who opens your link:** add it as a repository secret named `WINDY_API_KEY` (Settings → Secrets and variables → Actions), then re-run both workflows. It gets built into the site, so anyone can read it. Use a key whose usage you're happy to share.
   - **Server edition:** put it in `.env` as `WINDY_API_KEY=...` with `DEMO_MODE=false`.
3. **If cameras show without images:** your plan may return different fields. Check with
   `curl -H "x-windy-api-key: KEY" "https://api.windy.com/webcams/api/v3/webcams?nearby=46.02,7.75,25&include=images,location,player,urls&limit=2"`
   and adjust `parseWindy()` in `frontend/js/engine.js` and `parse_windy()` in `app/providers/webcams.py`.

## 3. Camera AI + Insights (optional, server edition)
- Deploy the server (Docker: `docker run -p 8000:8000 --env-file .env live-weather-cams`; any host such as Render, Fly.io, Railway or Cloud Run) with `VISION_ENABLED=true` and an Anthropic credential (`ANTHROPIC_API_KEY` on a server).
- Model choice: the default `claude-opus-5-6` costs about $0.01 per image and needs 30-day data retention on your org. `claude-haiku-5-5` is much cheaper. Compare accuracy in the Insights tab.

## 4. Before going public
- **Open-Meteo** is free for non-commercial use. A commercial app needs their API plan.
- **OpenStreetMap tiles** are fine for light use. For heavy traffic switch to a tile provider (MapTiler, Stadia) in `frontend/js/app.js` → `L.tileLayer(...)`.
- **Play Store:** the APK is debug-signed (fine for sideloading). For the Play Store, create an upload key and build a signed release bundle (`./gradlew bundleRelease`); the steps are in the Capacitor docs.
