// Data engines. Both return the same Report shape as the Python API (app/models.py::Report).
//   ServerEngine: calls the FastAPI backend (adds airport stations, camera AI, analytics log)
//   DirectEngine: calls public APIs straight from the browser (works on GitHub Pages / in the Android app)
import { settings, wmo } from "./util.js";

async function getJSON(url, opts = {}) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), opts.timeout || 15000);
  try {
    const res = await fetch(url, { headers: { Accept: "application/json", ...(opts.headers || {}) }, signal: ctrl.signal });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(body.detail || body.reason || body.message || `${res.status} ${res.statusText}`);
      err.status = res.status;
      throw err;
    }
    return body;
  } finally { clearTimeout(t); }
}

export class ServerEngine {
  name = "server";
  features = { metar: true, vision: true, analytics: true };
  geocode(q) { return getJSON(`api/geocode?q=${encodeURIComponent(q)}`); }
  conditions(params) {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v != null && v !== ""));
    return getJSON(`api/conditions?${qs}`, { timeout: 45000 });
  }
  analytics() { return getJSON("api/analytics"); }
  health() { return getJSON("api/health", { timeout: 2500 }); }
}

// ---------------- direct (browser-only) ----------------
const GEO = "https://geocoding-api.open-meteo.com/v1/search";
const FORECAST = "https://api.open-meteo.com/v1/forecast";
const AIR = "https://air-quality-api.open-meteo.com/v1/air-quality";
const WINDY = "https://api.windy.com/webcams/api/v3/webcams";
const CURRENT = "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,rain,snowfall,weather_code,cloud_cover,wind_speed_10m,wind_direction_10m,wind_gusts_10m";
const HOURLY = "visibility,snow_depth,temperature_2m,precipitation_probability,precipitation,weather_code,is_day";
const DAILY = "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,snowfall_sum,sunrise,sunset,uv_index_max";
const RADIUS_KM = 25, MAX_CAMS = 6;

export function haversineKm(lat1, lon1, lat2, lon2) {
  const r = Math.PI / 180, dp = (lat2 - lat1) * r, dl = (lon2 - lon1) * r;
  const a = Math.sin(dp / 2) ** 2 + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin(dl / 2) ** 2;
  return 2 * 6371.0088 * Math.asin(Math.min(1, Math.sqrt(a)));
}

const at = (series, key, i) => (series?.[key] || [])[i] ?? null;

export function parseOpenMeteo(data) {
  const cur = data.current || {}, hourly = data.hourly || {}, daily = data.daily || {};
  const times = hourly.time || [];
  const hourKey = (cur.time || "").slice(0, 13) + ":00";
  const idx = times.indexOf(hourKey);
  const offset = Number(data.utc_offset_seconds || 0);
  const code = cur.weather_code ?? null;
  const observed = cur.time ? new Date(Date.parse(cur.time + "Z") - offset * 1000).toISOString() : null;
  const weather = {
    source: "open-meteo", observed_at: observed, temperature_c: cur.temperature_2m ?? null,
    apparent_temperature_c: cur.apparent_temperature ?? null, humidity_pct: cur.relative_humidity_2m ?? null,
    precipitation_mm: cur.precipitation ?? null, rain_mm: cur.rain ?? null, snowfall_cm: cur.snowfall ?? null,
    snow_depth_m: idx >= 0 ? at(hourly, "snow_depth", idx) : null, weather_code: code, condition: wmo.describe(code),
    precip_class: wmo.precip(code), sky_class: wmo.sky(code), cloud_cover_pct: cur.cloud_cover ?? null,
    wind_speed_kmh: cur.wind_speed_10m ?? null, wind_gusts_kmh: cur.wind_gusts_10m ?? null,
    wind_direction_deg: cur.wind_direction_10m ?? null, visibility_m: idx >= 0 ? at(hourly, "visibility", idx) : null,
    is_day: cur.is_day == null ? null : Boolean(cur.is_day),
  };
  const start = Math.max(0, times.findIndex((t) => t >= hourKey));
  const hours = [];
  for (let i = start; i < Math.min(start + 24, times.length); i++) {
    const d = at(hourly, "is_day", i);
    hours.push({ time: times[i], temperature_c: at(hourly, "temperature_2m", i), precip_probability_pct: at(hourly, "precipitation_probability", i),
      precipitation_mm: at(hourly, "precipitation", i), weather_code: at(hourly, "weather_code", i), is_day: d == null ? null : Boolean(d) });
  }
  const days = (daily.time || []).map((date, i) => ({
    date, weather_code: at(daily, "weather_code", i), temp_max_c: at(daily, "temperature_2m_max", i), temp_min_c: at(daily, "temperature_2m_min", i),
    precipitation_mm: at(daily, "precipitation_sum", i), precip_probability_pct: at(daily, "precipitation_probability_max", i),
    snowfall_cm: at(daily, "snowfall_sum", i), sunrise: at(daily, "sunrise", i), sunset: at(daily, "sunset", i), uv_index_max: at(daily, "uv_index_max", i),
  }));
  return { weather, forecast: { timezone: data.timezone || null, utc_offset_seconds: offset, local_time: cur.time || null, hourly: hours, daily: days } };
}

const AQI_BANDS = [[50, "Good"], [100, "Moderate"], [150, "Unhealthy for sensitive groups"], [200, "Unhealthy"], [300, "Very unhealthy"], [1e9, "Hazardous"]];
export const aqiCategory = (us) => (us == null ? null : AQI_BANDS.find(([u]) => us <= u)[1]);

export function parseAir(data) {
  const c = data.current || {};
  return { source: "open-meteo", european_aqi: c.european_aqi ?? null, us_aqi: c.us_aqi ?? null, pm2_5: c.pm2_5 ?? null,
    pm10: c.pm10 ?? null, ozone: c.ozone ?? null, uv_index: c.uv_index ?? null, category: aqiCategory(c.us_aqi ?? null) };
}

export function parseWindy(data, lat, lon) {
  const now = Date.now();
  const str = (...v) => v.find((x) => typeof x === "string" && x) || null;
  const cams = (data.webcams || []).filter((w) => (w.webcamId ?? w.id) != null && (!w.status || w.status === "active")).map((w) => {
    const id = w.webcamId ?? w.id, loc = w.location || {}, img = w.images || {}, cur = img.current || {}, day = img.daylight || {};
    const player = w.player || {}, urls = w.urls || {};
    const updated = w.lastUpdatedOn ? Date.parse(w.lastUpdatedOn) : NaN;
    const dkm = loc.latitude != null && loc.longitude != null ? haversineKm(lat, lon, loc.latitude, loc.longitude) : null;
    return {
      id: `windy:${id}`, provider: "windy", title: w.title || `Webcam ${id}`, latitude: loc.latitude ?? null, longitude: loc.longitude ?? null,
      distance_km: dkm == null ? null : Math.round(dkm * 10) / 10,
      image_url: str(cur.preview, cur.thumbnail, day.preview), thumbnail_url: str(cur.thumbnail, cur.icon, day.thumbnail),
      player_url: str(typeof player.live === "string" ? player.live : null, typeof player.day === "string" ? player.day : null, player.day?.embed),
      detail_url: str(urls.detail, `https://www.windy.com/webcams/${id}`),
      last_updated: Number.isNaN(updated) ? null : new Date(updated).toISOString(),
      age_minutes: Number.isNaN(updated) ? null : Math.round((now - updated) / 6000) / 10,
      status: w.status || null, city: loc.city || null, country: loc.country || null, attribution: "Webcams provided by windy.com",
    };
  });
  cams.sort((a, b) => (a.image_url == null) - (b.image_url == null) || (a.distance_km ?? 1e9) - (b.distance_km ?? 1e9) || (a.age_minutes ?? 1e9) - (b.age_minutes ?? 1e9));
  return cams.slice(0, MAX_CAMS);
}

const LABEL = { none: "No precipitation", rain: "Raining", snow: "Snowing" };
const SKY_LABEL = { clear: "Clear", partly_cloudy: "Partly cloudy", overcast: "Overcast, dry", fog: "Foggy" };
export function headline(w, precipClass) {
  const bits = [];
  if (precipClass === "rain" || precipClass === "snow") bits.push(LABEL[precipClass]);
  else if (precipClass === "none") bits.push(SKY_LABEL[w?.sky_class] || LABEL.none);
  else if (w) bits.push(w.condition);
  if (w && w.temperature_c != null) bits.push(`${Math.round(w.temperature_c)} °C`);
  return bits.join(", ") || "No data";
}

// Windy's error replies carry no CORS header, so the browser only sees a network error ("Failed to fetch").
export function windyError(err) {
  if (err?.status === 401 || err?.status === 403 || err instanceof TypeError)
    return "Windy didn't accept the webcam request. Check your key in Settings: it must be a Webcams API key, copied in full, and new keys can take a few minutes to start working.";
  if (err?.status === 429) return "Windy webcam limit reached for this key; try again later.";
  return `Webcam data unavailable (${err?.message || "error"}).`;
}

export async function testWindyKey(key) {
  try {
    const d = await getJSON(`${WINDY}?nearby=46.0207,7.7491,25&include=images&limit=1`, { headers: { "x-windy-api-key": key }, timeout: 10000 });
    return { ok: true, message: `Key works: Windy returned ${d.total ?? (d.webcams || []).length} webcams near the test spot.` };
  } catch (e) {
    return { ok: false, message: windyError(e) };
  }
}

export class DirectEngine {
  name = "direct";
  features = { metar: false, vision: false, analytics: false };
  cache = new Map();

  async cached(key, ttlMs, fn) {
    const hit = this.cache.get(key);
    if (hit && hit.exp > Date.now()) return hit.value;
    const value = await fn();
    this.cache.set(key, { exp: Date.now() + ttlMs, value });
    return value;
  }

  async geocode(q) {
    const data = await this.cached(`geo:${q.toLowerCase()}`, 864e5, () => getJSON(`${GEO}?name=${encodeURIComponent(q)}&count=5&language=en&format=json`));
    return (data.results || []).filter((r) => r.latitude != null).map((r) => ({
      name: r.name, latitude: r.latitude, longitude: r.longitude, country: r.country || null, admin1: r.admin1 || null,
      timezone: r.timezone || null, elevation_m: r.elevation ?? null,
    }));
  }

  windyKey() { return settings().windyKey || window.APP_CONFIG?.windyKey || ""; }

  async conditions({ q, lat, lon, name }) {
    const t0 = performance.now();
    let place;
    if (lat != null && lon != null) place = { name: name || `${Number(lat).toFixed(3)}, ${Number(lon).toFixed(3)}`, latitude: Number(lat), longitude: Number(lon) };
    else {
      const m = await this.geocode(q);
      if (!m.length) throw new Error(`No place found for '${q}'.`);
      place = m[0];
    }
    const la = place.latitude, lo = place.longitude, ck = `${la.toFixed(3)},${lo.toFixed(3)}`;
    const timings = {}, warnings = [];
    const timed = async (k, p) => { const s = performance.now(); try { return await p; } finally { timings[k] = Math.round(performance.now() - s); } };
    const key = this.windyKey();
    const [wx, air, cams] = await Promise.allSettled([
      timed("weather", this.cached(`wx:${ck}`, 6e5, () => getJSON(`${FORECAST}?latitude=${la.toFixed(4)}&longitude=${lo.toFixed(4)}&current=${CURRENT}&hourly=${HOURLY}&daily=${DAILY}&forecast_days=7&timezone=auto`))),
      timed("air", this.cached(`air:${ck}`, 6e5, () => getJSON(`${AIR}?latitude=${la.toFixed(4)}&longitude=${lo.toFixed(4)}&current=european_aqi,us_aqi,pm2_5,pm10,ozone,uv_index`))),
      key ? timed("webcams", this.cached(`cams:${ck}`, 3e5, () => getJSON(`${WINDY}?nearby=${la.toFixed(5)},${lo.toFixed(5)},${RADIUS_KM}&include=images,location,player,urls&limit=12&lang=en`, { headers: { "x-windy-api-key": key } }))) : Promise.resolve(null),
    ]);
    let weather = null, forecast = null, airq = null, cameras = [];
    if (wx.status === "fulfilled") ({ weather, forecast } = parseOpenMeteo(wx.value));
    else warnings.push(wx.reason?.status === 429 ? "Weather service daily limit reached; try again later." : `Weather data unavailable (${wx.reason?.message || "error"}).`);
    if (air.status === "fulfilled") airq = parseAir(air.value);
    if (!key) warnings.push("Add a free Windy Webcams key in Settings to see live cameras.");
    else if (cams.status === "fulfilled") {
      cameras = parseWindy(cams.value || {}, la, lo);
      if (!cameras.length) warnings.push(`No public webcams found within ${RADIUS_KM} km.`);
    } else warnings.push(windyError(cams.reason));
    if (cameras[0]?.distance_km > 15) warnings.push("Nearest camera is more than 15 km away; local weather may differ.");

    const signals = weather?.precip_class ? [{ source: "weather_model", precip_class: weather.precip_class, detail: weather.condition, weight: 1 }] : [];
    const precipClass = weather?.precip_class ?? null;
    const ages = cameras.map((c) => c.age_minutes).filter((a) => a != null);
    const dists = cameras.map((c) => c.distance_km).filter((d) => d != null);
    return {
      generated_at: new Date().toISOString(), mode: "direct", place, weather, forecast, air: airq, metar: [], cameras, vision: [],
      consensus: { headline: headline(weather, precipClass), precip_class: precipClass, agreement: signals.length ? 1 : null, n_sources: signals.length, signals },
      coverage: { cameras_found: cameras.length, nearest_camera_km: dists.length ? Math.min(...dists) : null, freshest_image_minutes: ages.length ? Math.min(...ages) : null, radius_km: RADIUS_KM },
      warnings, timings_ms: { ...timings, total: Math.round(performance.now() - t0) },
    };
  }
}

export async function pickEngine() {
  const mode = window.APP_CONFIG?.engine || "auto";
  if (mode === "direct") return new DirectEngine();
  const server = new ServerEngine();
  if (mode === "server") return server;
  try { const h = await server.health(); if (h && h.status === "ok") { server.info = h; return server; } } catch { /* no server */ }
  return new DirectEngine();
}
