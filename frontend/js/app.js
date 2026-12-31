// Live Weather Cams UI. Plain ES modules, no build step.
import { pickEngine, testWindyKey } from "./engine.js";
import { $, $$, STAR, ageClass, ageText, compass, dist, esc, hhmm, icon, num, pct, precip, safeUrl, settings, snowCm, store, temp, weekday, wind } from "./util.js";

const QUICK = ["Zermatt", "London", "New York", "Reykjavik", "Tokyo", "Dubai", "Mumbai", "Sydney"];
const PRECIP_LABEL = { none: "Dry", rain: "Rain", snow: "Snow", unknown: "Unclear" };
let engine = null;
let current = null;        // last rendered report
let currentParams = null;  // params used to load it
let inflight = 0;

// ---------------- small UI helpers ----------------
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), 2600);
}
const metric = (k, v, sub = "") => `<div class="metric"><div class="k">${k}</div><div class="v">${v}</div>${sub ? `<div class="s">${sub}</div>` : ""}</div>`;
const placeKey = (p) => `${p.latitude.toFixed(3)},${p.longitude.toFixed(3)}`;
const favorites = () => store.get("favorites", []);
const isFav = (p) => favorites().some((f) => placeKey(f) === placeKey(p));
function toggleFav(p) {
  const favs = favorites();
  const i = favs.findIndex((f) => placeKey(f) === placeKey(p));
  if (i >= 0) favs.splice(i, 1); else favs.unshift({ name: p.name, country: p.country || null, admin1: p.admin1 || null, latitude: p.latitude, longitude: p.longitude });
  store.set("favorites", favs.slice(0, 30));
  return i < 0;
}
function addRecent(p) {
  const rec = store.get("recent", []).filter((r) => placeKey(r) !== placeKey(p));
  rec.unshift({ name: p.name, country: p.country || null, latitude: p.latitude, longitude: p.longitude });
  store.set("recent", rec.slice(0, 10));
}
function sceneClass(w) {
  if (!w) return "scene-overcast";
  const night = w.is_day === false;
  if (w.precip_class === "snow") return "scene-snow";
  if (w.precip_class === "rain") return night ? "scene-night-rain" : "scene-rain";
  if (w.sky_class === "fog") return "scene-fog";
  if (night) return "scene-night";
  return { clear: "scene-clear", partly_cloudy: "scene-partly", overcast: "scene-overcast" }[w.sky_class] || "scene-overcast";
}
function uvLabel(uv) {
  if (uv == null) return "";
  return uv < 3 ? "Low" : uv < 6 ? "Moderate" : uv < 8 ? "High" : uv < 11 ? "Very high" : "Extreme";
}
function tips(r) {
  const w = r.weather || {}, out = [];
  const t = w.apparent_temperature_c ?? w.temperature_c;
  const next = (r.forecast?.hourly || []).slice(0, 6);
  const rainSoon = next.find((h) => (h.precip_probability_pct ?? 0) >= 60);
  if (w.precip_class === "rain") out.push("Take an umbrella: it's raining now.");
  else if (rainSoon) out.push(`Rain likely around ${hhmm(rainSoon.time)} (${Math.round(rainSoon.precip_probability_pct)}%).`);
  if (w.precip_class === "snow") out.push("Snowing: roads may be slippery.");
  if (t != null && t <= 0) out.push("Freezing: wear a warm coat, hat and gloves.");
  else if (t != null && t >= 32) out.push("Very hot: drink water and avoid the midday sun.");
  if ((w.wind_gusts_kmh ?? 0) >= 60) out.push("Strong gusts: secure loose items.");
  if (w.sky_class === "fog" || (w.visibility_m != null && w.visibility_m < 1000)) out.push("Low visibility: drive with care.");
  const uv = r.air?.uv_index ?? r.forecast?.daily?.[0]?.uv_index_max;
  if (uv != null && uv >= 6) out.push(`UV is ${uvLabel(uv).toLowerCase()}: use sunscreen.`);
  if ((r.air?.us_aqi ?? 0) > 100) out.push(`Air quality is ${r.air.category.toLowerCase()}: limit long outdoor exercise.`);
  return out.slice(0, 3);
}

// ---------------- report rendering ----------------
function renderWelcome() {
  $("#report").innerHTML = `
    <div class="hero scene-partly welcome">
      <h1>What's the weather doing there right now?</h1>
      <p>Pick a place to see live public webcams with the measured weather, the next 24 hours and the week ahead.</p>
      <div class="chips-row">${QUICK.map((q) => `<button class="chip-btn" data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div>
      <button class="primary mt" data-locate>Use my location</button>
    </div>`;
}

function renderReport(r, { stale = false } = {}) {
  current = r;
  const w = r.weather || {}, c = r.consensus, f = r.forecast || { hourly: [], daily: [] }, today = f.daily?.[0] || {};
  const visionById = Object.fromEntries((r.vision || []).map((v) => [v.camera_id, v]));
  const placeLine = [r.place.admin1, r.place.country].filter(Boolean).join(", ");
  const multi = c.n_sources > 1;
  const agreeCls = c.agreement == null ? "" : c.agreement >= 0.75 ? "good" : c.agreement >= 0.5 ? "warn" : "bad";
  const tip = tips(r);

  $("#report").innerHTML = `
    ${stale ? `<div class="warnings">Offline: showing data from ${esc(new Date(r.generated_at).toLocaleString())}.</div>` : ""}
    <div class="hero ${sceneClass(w)}">
      <div class="hero-top">
        <div>
          <h1 class="place">${esc(r.place.name)}</h1>
          <div class="sub">${esc(placeLine)}${f.local_time ? ` · local time ${hhmm(f.local_time)}` : ""}</div>
        </div>
        <div class="hero-actions">
          <button class="icon-btn ghost" id="fav-btn" aria-label="Save place" title="Save place">${STAR(isFav(r.place))}</button>
          <button class="icon-btn ghost" id="share-btn" aria-label="Share" title="Share">
            <svg viewBox="0 0 24 24" width="22" height="22"><path d="M12 3v12M7 8l5-5 5 5M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </button>
        </div>
      </div>
      <div class="hero-main">
        ${icon(w.weather_code, w.is_day !== false, 84)}
        <div class="temp-big">${temp(w.temperature_c)}</div>
        <div>
          <div class="headline">${esc(c.headline.replace(/, -?\d+ °C$/, ""))}</div>
          <div class="sub">Feels ${temp(w.apparent_temperature_c)} · H ${temp(today.temp_max_c)} L ${temp(today.temp_min_c)}</div>
          <div class="sub">Sunrise ${hhmm(today.sunrise)} · Sunset ${hhmm(today.sunset)}</div>
        </div>
      </div>
      <div class="hero-foot">
        ${multi ? `<span class="pill ${agreeCls}" title="Weighted share of sources (weather model, airport stations, camera AI) agreeing on rain / snow / dry">${pct(c.agreement)} of ${c.n_sources} sources agree</span>` : `<span class="pill">Source: weather model</span>`}
        <span class="pill">${r.coverage.cameras_found} webcam${r.coverage.cameras_found === 1 ? "" : "s"} within ${dist(r.coverage.radius_km, 0)}</span>
      </div>
    </div>

    ${r.warnings.length ? `<div class="warnings"><ul>${r.warnings.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
    ${tip.length ? `<div class="card tips">${tip.map((t) => `<div>${esc(t)}</div>`).join("")}</div>` : ""}

    <div class="card">
      <div class="row-between"><h3>Live webcams</h3>${r.cameras.length > 1 ? `<div class="row"><button class="icon-btn" data-cam-nav="-1" aria-label="Previous camera">‹</button><button class="icon-btn" data-cam-nav="1" aria-label="Next camera">›</button></div>` : ""}</div>
      ${r.cameras.length ? `<div class="cams" id="cams">${r.cameras.map((cam) => camCard(cam, visionById[cam.id])).join("")}</div>`
        : `<p class="muted">No public webcams here yet. Many places have none, so the measured weather is the best guide.</p>`}
    </div>

    ${f.hourly?.length ? `<div class="card"><h3>Next 24 hours</h3><div class="hours scroll">${f.hourly.map((h, i) => `
      <div class="hour">
        <div class="t">${i === 0 ? "Now" : hhmm(h.time)}</div>
        ${icon(h.weather_code, h.is_day !== false, 32)}
        <div class="v">${temp(h.temperature_c)}</div>
        <div class="pp" title="Chance of precipitation"><span style="height:${Math.round(h.precip_probability_pct ?? 0)}%"></span></div>
        <div class="s">${h.precip_probability_pct == null ? "" : Math.round(h.precip_probability_pct) + "%"}</div>
      </div>`).join("")}</div></div>` : ""}

    ${f.daily?.length ? weekCard(f.daily) : ""}

    <div class="card">
      <h3>Details</h3>
      <div class="metrics">
        ${metric("Humidity", num(w.humidity_pct, 0, "%"))}
        ${metric("Wind", wind(w.wind_speed_kmh), `${compass(w.wind_direction_deg)} · gusts ${wind(w.wind_gusts_kmh)}`)}
        ${metric("Precipitation now", precip(w.precipitation_mm), w.snowfall_cm ? `snow ${snowCm(w.snowfall_cm)}` : "")}
        ${metric("Snow on ground", w.snow_depth_m != null ? snowCm(w.snow_depth_m * 100) : "–")}
        ${metric("Visibility", w.visibility_m != null ? dist(w.visibility_m / 1000) : "–")}
        ${metric("Cloud cover", num(w.cloud_cover_pct, 0, "%"))}
        ${metric("UV index", num(r.air?.uv_index ?? today.uv_index_max, 1), uvLabel(r.air?.uv_index ?? today.uv_index_max))}
        ${metric("Air quality (US AQI)", num(r.air?.us_aqi, 0), esc(r.air?.category || ""))}
        ${metric("PM2.5", num(r.air?.pm2_5, 1, " µg/m³"))}
      </div>
    </div>

    ${multi ? `<div class="card"><h3>How the sources compare</h3>
      <table><thead><tr><th>Source</th><th>Says</th><th>Detail</th><th class="num">Weight</th></tr></thead>
      <tbody>${c.signals.map((s) => `<tr><td>${esc(sourceName(s.source))}</td><td>${esc(PRECIP_LABEL[s.precip_class] || "–")}</td><td>${esc(s.detail || "")}</td><td class="num">${s.weight.toFixed(2)}</td></tr>`).join("")}</tbody></table>
      <p class="muted small">Airport station 1.5 × distance decay; weather model 1.0; camera AI = confidence × distance × freshness.</p></div>` : ""}

    ${r.metar?.length ? `<div class="card"><h3>Nearby airport stations</h3><div class="scroll"><table>
      <thead><tr><th>Station</th><th class="num">Dist</th><th class="num">Temp</th><th class="num">Vis</th><th>Weather</th><th class="num">Age</th></tr></thead>
      <tbody>${r.metar.map((m) => `<tr><td class="name">${esc(m.station_id)} <span class="muted small">${esc(m.name || "")}</span></td><td class="num">${dist(m.distance_km, 0)}</td><td class="num">${temp(m.temperature_c)}</td><td class="num">${m.visibility_km != null ? dist(m.visibility_km) : "–"}</td><td>${esc(m.wx_string || "–")}${m.fog ? " · fog" : ""}</td><td class="num">${ageText(m.age_minutes)}</td></tr>`).join("")}</tbody></table></div></div>` : ""}

    <p class="muted small foot">Updated ${esc(new Date(r.generated_at).toLocaleTimeString())} · ${esc(r.mode)} data · ${Object.entries(r.timings_ms).map(([k, v]) => `${esc(k)} ${v} ms`).join(" · ")}</p>`;

  $("#fav-btn").onclick = () => { const on = toggleFav(r.place); $("#fav-btn").innerHTML = STAR(on); toast(on ? "Saved" : "Removed from saved"); };
  $("#share-btn").onclick = () => share(r);
  $$("[data-cam-nav]").forEach((b) => (b.onclick = () => {
    const el = $("#cams"); el.scrollBy({ left: Number(b.dataset.camNav) * el.clientWidth * 0.9, behavior: "smooth" });
  }));
  $$(".cam img").forEach((img) => img.addEventListener("error", () => { img.replaceWith(Object.assign(document.createElement("div"), { className: "img-missing", textContent: "Image unavailable" })); }, { once: true }));
}

function weekCard(days) {
  const lo = Math.min(...days.map((d) => d.temp_min_c ?? Infinity)), hi = Math.max(...days.map((d) => d.temp_max_c ?? -Infinity));
  const span = Math.max(1, hi - lo);
  return `<div class="card"><h3>7 days</h3><div class="days">${days.map((d, i) => {
    const left = ((d.temp_min_c - lo) / span) * 100, width = ((d.temp_max_c - d.temp_min_c) / span) * 100;
    return `<div class="day">
      <div class="dn">${esc(weekday(d.date, i))}</div>
      ${icon(d.weather_code, true, 30)}
      <div class="dp">${d.precip_probability_pct != null && d.precip_probability_pct >= 20 ? Math.round(d.precip_probability_pct) + "%" : ""}</div>
      <div class="tmin">${temp(d.temp_min_c)}</div>
      <div class="range"><span style="left:${left}%;width:${Math.max(4, width)}%"></span></div>
      <div class="tmax">${temp(d.temp_max_c)}</div>
    </div>`; }).join("")}</div></div>`;
}

function sourceName(s) {
  if (s.startsWith("camera_ai:")) {
    const cam = (current?.cameras || []).find((c) => c.id === s.slice(10));
    return `Camera AI · ${cam ? cam.title : "webcam"}`;
  }
  return s.replace(/^metar:/, "Airport ").replace("weather_model", "Weather model");
}

function camCard(cam, vision) {
  const img = safeUrl(cam.image_url), detail = safeUrl(cam.detail_url), player = safeUrl(cam.player_url);
  let ai = "";
  if (vision?.result) {
    const v = vision.result;
    ai = `<div class="ai"><b>Camera AI:</b> ${esc(PRECIP_LABEL[v.precipitation])} · ${esc(v.sky.replace("_", " "))} · ${esc(v.light)} · ${pct(v.confidence)} sure
      ${v.snow_on_ground ? '<span class="chip">snow on ground</span>' : ""}${v.wet_surfaces ? '<span class="chip">wet surfaces</span>' : ""}${!v.image_usable ? '<span class="chip bad">image unusable</span>' : ""}
      <div class="muted small">${esc(v.notes)}</div></div>`;
  } else if (vision?.error) ai = `<div class="ai muted small">Camera AI: ${esc(vision.error)}</div>`;
  return `<article class="cam">
    ${img ? `<img src="${esc(img)}" alt="${esc(cam.title)}" loading="lazy" referrerpolicy="no-referrer">` : `<div class="img-missing">No image</div>`}
    <div class="body">
      <div class="title">${esc(cam.title)}</div>
      <div class="chips"><span class="chip">${dist(cam.distance_km)} away</span><span class="chip ${ageClass(cam.age_minutes)}">${ageText(cam.age_minutes)}</span>${cam.city ? `<span class="chip">${esc(cam.city)}</span>` : ""}</div>
      ${ai}
      <div class="muted small">${esc(cam.attribution || cam.provider)}${detail ? ` · <a href="${esc(detail)}" target="_blank" rel="noopener">source</a>` : ""}${player ? ` · <a href="${esc(player)}" target="_blank" rel="noopener">timelapse</a>` : ""}</div>
    </div></article>`;
}

async function share(r) {
  const url = new URL(location.href.split("?")[0]);
  url.search = new URLSearchParams({ lat: r.place.latitude.toFixed(4), lon: r.place.longitude.toFixed(4), name: r.place.name });
  const text = `${r.place.name}: ${r.consensus.headline}`;
  try {
    if (navigator.share) await navigator.share({ title: "Live Weather Cams", text, url: url.href });
    else { await navigator.clipboard.writeText(`${text} ${url.href}`); toast("Link copied"); }
  } catch { /* user cancelled */ }
}

// ---------------- loading ----------------
async function loadConditions(params, { quiet = false } = {}) {
  const my = ++inflight;
  showTab("now");
  if (!quiet) $("#report").innerHTML = `<div class="loading"><div class="spinner"></div>Checking webcams, weather and forecast…</div>`;
  try {
    const r = await engine.conditions(params);
    if (my !== inflight) return;
    currentParams = { lat: r.place.latitude, lon: r.place.longitude, name: r.place.name };
    renderReport(r);
    drawOnMap(r);
    addRecent(r.place);
    store.set("last", r);
    const qs = new URLSearchParams({ lat: r.place.latitude.toFixed(4), lon: r.place.longitude.toFixed(4), name: r.place.name });
    history.replaceState(null, "", `?${qs}`);
  } catch (e) {
    if (my !== inflight) return;
    const last = store.get("last", null);
    if (last && !navigator.onLine) { renderReport(last, { stale: true }); return; }
    $("#report").innerHTML = `<div class="error">${esc(e.message)}</div>`;
  }
}

// search + suggestions
function initSearch() {
  const input = $("#search-input"), sugg = $("#suggestions");
  let timer = null, items = [], active = -1;
  const close = () => { sugg.hidden = true; active = -1; };
  const choose = (p) => { close(); input.value = p.name; input.blur(); loadConditions({ lat: p.latitude, lon: p.longitude, name: p.name }); };
  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2) return close();
    timer = setTimeout(async () => {
      try {
        items = await engine.geocode(q);
        sugg.innerHTML = items.map((p, i) => `<li role="option" data-i="${i}">${esc(p.name)} <span class="muted small">${esc([p.admin1, p.country].filter(Boolean).join(", "))}</span></li>`).join("");
        sugg.hidden = !items.length; active = -1;
      } catch { close(); }
    }, 250);
  });
  input.addEventListener("keydown", (e) => {
    if (sugg.hidden) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      active = (active + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      $$("li", sugg).forEach((li, i) => li.classList.toggle("active", i === active));
    } else if (e.key === "Escape") close();
  });
  sugg.addEventListener("click", (e) => { const li = e.target.closest("li"); if (li) choose(items[Number(li.dataset.i)]); });
  document.addEventListener("click", (e) => { if (!e.target.closest(".search")) close(); });
  $("#search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    if (active >= 0 && items[active]) return choose(items[active]);
    const q = input.value.trim();
    close(); input.blur();
    if (q) loadConditions({ q });
  });
}

function locate() {
  if (!navigator.geolocation) return toast("Location isn't available on this device.");
  toast("Finding your location…");
  navigator.geolocation.getCurrentPosition(
    (pos) => loadConditions({ lat: pos.coords.latitude, lon: pos.coords.longitude, name: "My location" }),
    () => toast("Couldn't get your location. Check location permission."),
    { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
  );
}

// ---------------- map + radar ----------------
let map = null, markers = null, radarLayer = null;
function initMap() {
  if (map || typeof L === "undefined") return;
  map = L.map("map", { worldCopyJump: true, zoomControl: true }).setView([30, 10], 2);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18, attribution: "© OpenStreetMap contributors" }).addTo(map);
  markers = L.layerGroup().addTo(map);
  map.on("click", (e) => loadConditions({ lat: e.latlng.lat, lon: e.latlng.lng }));
  $("#radar-toggle").addEventListener("change", (e) => (e.target.checked ? addRadar() : radarLayer && map.removeLayer(radarLayer)));
  addRadar();
  if (current) drawOnMap(current);
}
async function addRadar() {
  try {
    const res = await fetch("https://api.rainviewer.com/public/weather-maps.json");
    const data = await res.json();
    const frame = data.radar?.past?.at(-1);
    if (!frame) throw new Error("no frames");
    if (radarLayer) map.removeLayer(radarLayer);
    radarLayer = L.tileLayer(`${data.host}${frame.path}/256/{z}/{x}/{y}/2/1_1.png`, { opacity: 0.6, maxNativeZoom: 7, maxZoom: 18, attribution: "Radar © RainViewer" }).addTo(map);
    $("#radar-time").textContent = `Radar at ${new Date(frame.time * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
  } catch { $("#radar-time").textContent = "Radar unavailable"; }
}
const pin = (cls) => L.divIcon({ className: "", html: `<span class="pin ${cls}"></span>`, iconSize: [18, 18], iconAnchor: [9, 9] });
function drawOnMap(r) {
  if (!map) return;
  markers.clearLayers();
  const p = r.place;
  L.circle([p.latitude, p.longitude], { radius: r.coverage.radius_km * 1000, color: "#1d6fd8", weight: 1, fillOpacity: 0.05 }).addTo(markers);
  L.marker([p.latitude, p.longitude], { icon: pin("pin-place") }).bindPopup(`<b>${esc(p.name)}</b><br>${esc(r.consensus.headline)}`).addTo(markers);
  for (const c of r.cameras) if (c.latitude != null) L.marker([c.latitude, c.longitude], { icon: pin("pin-cam") }).bindPopup(`${esc(c.title)}<br>${dist(c.distance_km)} · ${ageText(c.age_minutes)}`).addTo(markers);
  for (const m of r.metar || []) L.marker([m.latitude, m.longitude], { icon: pin("pin-metar") }).bindPopup(`Airport ${esc(m.station_id)}<br>${esc(m.wx_string || "no weather")}`).addTo(markers);
  map.setView([p.latitude, p.longitude], r.cameras.length ? 10 : 8);
}

// ---------------- saved ----------------
async function renderSaved() {
  const favs = favorites(), list = $("#saved-list");
  list.innerHTML = favs.length ? favs.map((f, i) => `<button class="saved-card" data-i="${i}"><div class="sc-name">${esc(f.name)}</div><div class="muted small">${esc(f.country || "")}</div><div class="sc-body" id="sc-${i}"><div class="spinner sm"></div></div></button>`).join("")
    : `<p class="muted">Nothing saved yet.</p>`;
  $$(".saved-card", list).forEach((b) => (b.onclick = () => { const f = favs[Number(b.dataset.i)]; loadConditions({ lat: f.latitude, lon: f.longitude, name: f.name }); }));
  const rec = store.get("recent", []);
  $("#recent-list").innerHTML = rec.map((p, i) => `<button class="chip-btn" data-r="${i}">${esc(p.name)}</button>`).join("") || `<span class="muted">No recent places.</span>`;
  $$("[data-r]").forEach((b) => (b.onclick = () => { const p = rec[Number(b.dataset.r)]; loadConditions({ lat: p.latitude, lon: p.longitude, name: p.name }); }));
  // fill in live summaries, 3 at a time
  let next = 0;
  const worker = async () => {
    while (next < favs.length) {
      const i = next++, f = favs[i], el = $(`#sc-${i}`);
      try {
        const r = await engine.conditions({ lat: f.latitude, lon: f.longitude, name: f.name, vision: false });
        if (el) el.innerHTML = `${icon(r.weather?.weather_code, r.weather?.is_day !== false, 40)}<span class="sc-temp">${temp(r.weather?.temperature_c)}</span><div class="small">${esc(r.consensus.headline.replace(/, -?\d+ °C$/, ""))}</div><div class="muted small">${r.coverage.cameras_found} cams</div>`;
      } catch { if (el) el.innerHTML = `<span class="muted small">Unavailable</span>`; }
    }
  };
  await Promise.all([worker(), worker(), worker()]);
}

// ---------------- insights (server only) ----------------
async function loadAnalytics() {
  const body = $("#analytics-body");
  body.innerHTML = `<div class="loading"><div class="spinner"></div>Loading…</div>`;
  try {
    const a = await engine.analytics();
    const cov = a.coverage, lat = a.latency, fr = a.image_freshness;
    body.innerHTML = `
      <div class="card"><h3>Camera coverage</h3><div class="metrics">${metric("≤10 km", pct(cov.share_with_camera_within_10km))}${metric("≤25 km", pct(cov.share_with_camera_within_25km))}${metric("No camera", pct(cov.share_with_no_camera))}</div>
        <p class="muted small">Share of ${cov.requests} lookups with a camera within the distance. Median cameras per lookup: ${num(cov.median_cameras_per_request, 1)}.</p></div>
      <div class="card"><h3>Speed and freshness</h3><div class="metrics">${metric("p50 latency", num(lat.p50_ms, 0, " ms"))}${metric("p95 latency", num(lat.p95_ms, 0, " ms"))}${metric("p50 image age", num(fr.p50_min, 0, " min"))}</div>
        <p class="muted small">${pct(fr.share_older_than_60min)} of images shown were older than 60 min (n=${fr.n}).</p></div>
      ${cmCard("Camera AI vs airport station", a.vision_vs_metar)}${cmCard("Camera AI vs weather model", a.vision_vs_model)}${cmCard("Weather model vs airport station", a.model_vs_metar)}
      <div class="card"><h3>Most looked-up places</h3><table><thead><tr><th>Place</th><th class="num">Lookups</th><th class="num">Avg cams</th></tr></thead>
        <tbody>${a.top_places.map((p) => `<tr><td>${esc(p.place_name)} <span class="muted small">${esc(p.country || "")}</span></td><td class="num">${p.requests}</td><td class="num">${p.avg_cameras}</td></tr>`).join("") || '<tr><td colspan="3">No data yet</td></tr>'}</tbody></table></div>`;
  } catch (e) { body.innerHTML = `<div class="error">${esc(e.message)}</div>`; }
}
function cmCard(title, m) {
  const cls = ["none", "rain", "snow"];
  const extra = m.share_unusable_or_unknown != null ? ` · ${pct(m.share_unusable_or_unknown)} of AI labels unusable/unknown` : "";
  return `<div class="card"><h3>${esc(title)}</h3><table class="cm"><thead><tr><th>actual ↓ / predicted →</th>${cls.map((c) => `<th class="num">${c}</th>`).join("")}<th class="num">recall</th></tr></thead>
    <tbody>${cls.map((r) => `<tr><th>${r}</th>${cls.map((p) => `<td class="${r === p ? "hit" : ""}">${m.matrix[r][p]}</td>`).join("")}<td>${pct(m.per_class[r].recall)}</td></tr>`).join("")}
    <tr><th>precision</th>${cls.map((c) => `<td>${pct(m.per_class[c].precision)}</td>`).join("")}<td></td></tr></tbody></table>
    <p class="muted small">n=${m.n} · accuracy ${pct(m.accuracy)}${extra}</p></div>`;
}

// ---------------- settings ----------------
function initSettings() {
  const form = $("#settings-form"), s = settings();
  form.units.value = s.units;
  $("#windy-key").value = s.windyKey || "";
  $("#windy-fieldset").hidden = engine.name !== "direct";
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    store.set("settings", { ...settings(), units: form.units.value, windyKey: $("#windy-key").value.trim() });
    $("#settings-saved").hidden = false; setTimeout(() => ($("#settings-saved").hidden = true), 2000);
    if (engine.cache) engine.cache.clear();
    if (currentParams) loadConditions(currentParams, { quiet: true });
  });
  $("#test-key").onclick = async () => {
    const key = $("#windy-key").value.trim(), out = $("#key-result");
    if (!key) { out.textContent = "Paste a key first."; out.className = "small bad-text"; return; }
    out.textContent = "Testing…"; out.className = "small muted";
    const r = await testWindyKey(key);
    out.textContent = r.message; out.className = "small " + (r.ok ? "good-text" : "bad-text");
  };
  form.units.forEach((r) => r.addEventListener("change", () => { store.set("settings", { ...settings(), units: form.units.value }); if (current) renderReport(current); }));
  $("#about-engine").innerHTML = engine.name === "server"
    ? `<b>Mode:</b> server (${esc(engine.info?.mode || "")}): includes airport stations${engine.info?.providers?.vision !== "disabled" ? " and camera AI" : ""}.`
    : `<b>Mode:</b> standalone: data comes straight from public APIs on your device.`;
}

// ---------------- tabs ----------------
function showTab(tab) {
  $$(".tab, .bottom-nav button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  $$(".view").forEach((v) => (v.hidden = v.id !== `view-${tab}`));
  if (tab === "map") { initMap(); setTimeout(() => map && map.invalidateSize(), 60); }
  if (tab === "saved") renderSaved();
  if (tab === "insights") loadAnalytics();
}

// ---------------- boot ----------------
async function boot() {
  engine = await pickEngine();
  const badge = $("#mode-badge");
  if (engine.info?.mode === "demo") { badge.textContent = "Demo data"; badge.hidden = false; }
  if (engine.features.analytics) $$('[data-tab="insights"]').forEach((b) => (b.hidden = false));
  $$(".tab, .bottom-nav button").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
  $("#locate-btn").onclick = locate;
  document.addEventListener("click", (e) => {
    const q = e.target.closest("[data-q]"); if (q) loadConditions({ q: q.dataset.q });
    if (e.target.closest("[data-locate]")) locate();
  });
  $("#refresh-analytics").onclick = loadAnalytics;
  initSearch();
  initSettings();

  // install prompt (Android Chrome)
  let deferred = null;
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); deferred = e; $("#install-btn").hidden = false; });
  $("#install-btn").onclick = async () => { if (!deferred) return; deferred.prompt(); await deferred.userChoice; deferred = null; $("#install-btn").hidden = true; };
  if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("sw.js").catch(() => {});

  // refresh every 10 minutes while visible
  setInterval(() => { if (document.visibilityState === "visible" && currentParams) loadConditions(currentParams, { quiet: true }); }, 600000);

  const params = new URLSearchParams(location.search);
  if (params.get("q") || (params.get("lat") && params.get("lon"))) {
    const p = Object.fromEntries(params);
    if (p.q) $("#search-input").value = p.q;
    loadConditions(p);
  } else {
    const last = store.get("last", null);
    if (last) loadConditions({ lat: last.place.latitude, lon: last.place.longitude, name: last.place.name });
    else renderWelcome();
  }
}
boot();
