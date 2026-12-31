/* Live Weather Cams frontend: plain JS, no build step. Talks to the FastAPI JSON API. */
(() => {
  "use strict";

  const $ = (sel, el = document) => el.querySelector(sel);
  const reportEl = $("#report");
  const QUICK = ["Zermatt", "London", "New York", "Reykjavik", "Tokyo", "Dubai", "Mumbai", "Nairobi"];
  const PRECIP_ICON = { none: "☀️", rain: "🌧️", snow: "❄️" };
  const SKY_ICON = { clear: "☀️", partly_cloudy: "⛅", overcast: "☁️", fog: "🌫️" };
  const headlineIcon = (c, w) => {
    if (c.precip_class === "rain" || c.precip_class === "snow") return PRECIP_ICON[c.precip_class];
    if (w.is_day === false && (w.sky_class === "clear" || w.sky_class === "partly_cloudy")) return "🌙";
    return SKY_ICON[w.sky_class] || PRECIP_ICON[c.precip_class] || "";
  };
  const PRECIP_LABEL = { none: "No precipitation", rain: "Rain", snow: "Snow", unknown: "Unclear" };

  // ---------- helpers ----------
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (v, digits = 0, unit = "") => (v === null || v === undefined || Number.isNaN(v) ? "–" : `${Number(v).toFixed(digits)}${unit}`);
  const pct = (v) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);
  const ageText = (min) => {
    if (min === null || min === undefined) return "age unknown";
    if (min < 1) return "just now";
    if (min < 60) return `${Math.round(min)} min ago`;
    if (min < 1440) return `${(min / 60).toFixed(1)} h ago`;
    return `${Math.round(min / 1440)} d ago`;
  };
  const ageClass = (min) => (min === null || min === undefined ? "" : min <= 15 ? "good" : min <= 60 ? "warn" : "bad");
  const compass = (deg) => (deg === null || deg === undefined ? "" : ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(deg / 45) % 8]);
  const safeUrl = (u) => {
    if (!u) return null;
    try { const url = new URL(u, location.origin); return ["http:", "https:"].includes(url.protocol) ? url.href : null; } catch { return null; }
  };

  async function api(path) {
    const res = await fetch(path, { headers: { Accept: "application/json" } });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || `${res.status} ${res.statusText}`);
    return body;
  }

  // ---------- map ----------
  let map = null, layer = null;
  function initMap() {
    if (typeof L === "undefined") {
      $("#map").innerHTML = '<div class="map-fallback">Map library failed to load.<br>Search still works.</div>';
      return;
    }
    map = L.map("map", { worldCopyJump: true }).setView([30, 10], 2);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    layer = L.layerGroup().addTo(map);
    map.on("click", (e) => loadConditions({ lat: e.latlng.lat, lon: e.latlng.lng }));
  }

  function drawOnMap(r) {
    if (!map) return;
    layer.clearLayers();
    const p = r.place;
    L.circle([p.latitude, p.longitude], { radius: r.coverage.radius_km * 1000, color: "#2563eb", weight: 1, fillOpacity: 0.04 }).addTo(layer);
    L.marker([p.latitude, p.longitude]).bindPopup(`<b>${esc(p.name)}</b><br>${esc(r.consensus.headline)}`).addTo(layer);
    for (const c of r.cameras) {
      if (c.latitude == null) continue;
      L.circleMarker([c.latitude, c.longitude], { radius: 7, color: "#fff", weight: 2, fillColor: "#16a34a", fillOpacity: 1 })
        .bindPopup(`📷 ${esc(c.title)}<br>${fmt(c.distance_km, 1, " km")} · ${ageText(c.age_minutes)}`).addTo(layer);
    }
    for (const m of r.metar) {
      L.circleMarker([m.latitude, m.longitude], { radius: 6, color: "#fff", weight: 2, fillColor: "#7c3aed", fillOpacity: 1 })
        .bindPopup(`✈ ${esc(m.station_id)} ${esc(m.name || "")}<br>${esc(m.wx_string || "no weather")} · ${fmt(m.distance_km, 0, " km")}`).addTo(layer);
    }
    map.setView([p.latitude, p.longitude], r.cameras.length ? 10 : 9);
  }

  // ---------- rendering ----------
  function renderReport(r) {
    const w = r.weather || {};
    const c = r.consensus;
    const visionById = Object.fromEntries((r.vision || []).map((v) => [v.camera_id, v]));
    const agreeColor = c.agreement == null ? "#94a3b8" : c.agreement >= 0.75 ? "#16a34a" : c.agreement >= 0.5 ? "#d97706" : "#dc2626";
    const placeLine = [r.place.admin1, r.place.country].filter(Boolean).join(", ");

    reportEl.innerHTML = `
      ${r.warnings.length ? `<div class="warnings"><ul>${r.warnings.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
      <div class="card headline">
        <div>
          <div class="place">${esc(r.place.name)}${placeLine ? " · " + esc(placeLine) : ""} · ${r.place.latitude.toFixed(3)}, ${r.place.longitude.toFixed(3)}</div>
          <div class="big">${headlineIcon(c, w)} ${esc(c.headline)}</div>
          <div class="sub">${esc(w.condition || "")}${w.observed_at ? " · model time " + new Date(w.observed_at).toUTCString().slice(17, 22) + " UTC" : ""}</div>
        </div>
        <div class="agree" title="Weighted share of sources (weather model, airport stations, camera AI) that agree on the precipitation label">
          <div class="k">Source agreement</div>
          <div class="pct" style="color:${agreeColor}">${pct(c.agreement)}</div>
          <div class="meter"><span style="width:${(c.agreement || 0) * 100}%;background:${agreeColor}"></span></div>
          <div class="timings">${c.n_sources} sources</div>
        </div>
      </div>

      <div class="card">
        <h3>Measured weather <span class="attr">(${esc(w.source || "n/a")})</span></h3>
        <div class="metrics">
          ${metric("Temperature", fmt(w.temperature_c, 1, " °C"))}
          ${metric("Feels like", fmt(w.apparent_temperature_c, 1, " °C"))}
          ${metric("Humidity", fmt(w.humidity_pct, 0, " %"))}
          ${metric("Precipitation", fmt(w.precipitation_mm, 1, " mm"))}
          ${metric("Snowfall", fmt(w.snowfall_cm, 1, " cm"))}
          ${metric("Snow depth", fmt(w.snow_depth_m != null ? w.snow_depth_m * 100 : null, 0, " cm"))}
          ${metric("Wind", `${fmt(w.wind_speed_kmh, 0, " km/h")} ${compass(w.wind_direction_deg)}`)}
          ${metric("Gusts", fmt(w.wind_gusts_kmh, 0, " km/h"))}
          ${metric("Cloud cover", fmt(w.cloud_cover_pct, 0, " %"))}
          ${metric("Visibility", w.visibility_m != null ? fmt(w.visibility_m / 1000, 1, " km") : "–")}
        </div>
      </div>

      <div class="card">
        <h3>Live webcams · ${r.coverage.cameras_found} within ${fmt(r.coverage.radius_km, 0, " km")}</h3>
        ${r.cameras.length ? `<div class="cams">${r.cameras.map((cam) => camCard(cam, visionById[cam.id])).join("")}</div>`
          : `<p class="note">No public webcams nearby. Many places have none, so the measured weather above is the best signal here.</p>`}
      </div>

      <div class="card">
        <h3>How the sources compare</h3>
        <table>
          <thead><tr><th>Source</th><th>Says</th><th>Detail</th><th class="num">Weight</th></tr></thead>
          <tbody>${c.signals.map((s) => `<tr><td>${esc(sourceName(s.source))}</td><td>${PRECIP_ICON[s.precip_class] || ""} ${esc(PRECIP_LABEL[s.precip_class] || "–")}</td><td>${esc(s.detail || "")}</td><td class="num">${s.weight.toFixed(2)}</td></tr>`).join("") || '<tr><td colspan="4">No signals</td></tr>'}</tbody>
        </table>
        <p class="note">Weights: airport station 1.5 × distance decay; weather model 1.0; camera AI = confidence × distance × freshness decay.</p>
      </div>

      ${r.metar.length ? `<div class="card"><h3>Nearby airport stations (METAR)</h3>
        <table><thead><tr><th>Station</th><th class="num">Dist</th><th class="num">Temp</th><th class="num">Vis</th><th>Weather</th><th class="num">Age</th></tr></thead>
        <tbody>${r.metar.map((m) => `<tr><td>${esc(m.station_id)} <span class="attr">${esc(m.name || "")}</span></td><td class="num">${fmt(m.distance_km, 0, " km")}</td><td class="num">${fmt(m.temperature_c, 0, " °C")}</td><td class="num">${fmt(m.visibility_km, 1, " km")}</td><td>${esc(m.wx_string || "–")}${m.fog ? " · fog" : ""}</td><td class="num">${ageText(m.age_minutes)}</td></tr>
          <tr><td colspan="6" class="raw">${esc(m.raw || "")}</td></tr>`).join("")}</tbody></table></div>` : ""}

      <p class="timings">Mode: ${esc(r.mode)} · generated ${new Date(r.generated_at).toLocaleTimeString()} · timings (ms): ${Object.entries(r.timings_ms).map(([k, v]) => `${esc(k)} ${v}`).join(", ")}</p>
    `;
  }

  const metric = (k, v) => `<div class="metric"><div class="k">${k}</div><div class="v">${v}</div></div>`;
  const sourceName = (s) => s.replace(/^metar:/, "Airport ").replace(/^camera_ai:/, "Camera AI · ").replace("weather_model", "Weather model");

  function camCard(cam, vision) {
    const img = safeUrl(cam.image_url);
    const detail = safeUrl(cam.detail_url);
    const player = safeUrl(cam.player_url);
    let ai = "";
    if (vision && vision.result) {
      const v = vision.result;
      ai = `<div class="ai"><b>Camera AI:</b> ${PRECIP_ICON[v.precipitation] || ""} ${esc(PRECIP_LABEL[v.precipitation])} · ${esc(v.sky.replace("_", " "))} · ${esc(v.light)} · conf ${pct(v.confidence)}
        ${v.snow_on_ground ? '<span class="chip">snow on ground</span>' : ""} ${v.wet_surfaces ? '<span class="chip">wet surfaces</span>' : ""} ${!v.image_usable ? '<span class="chip bad">image unusable</span>' : ""}
        <div class="attr">${esc(v.notes)}</div></div>`;
    } else if (vision && vision.error) {
      ai = `<div class="ai attr">Camera AI: ${esc(vision.error)}</div>`;
    }
    return `<div class="cam">
      ${img ? `<img src="${esc(img)}" alt="${esc(cam.title)}" loading="lazy" referrerpolicy="no-referrer">` : `<img alt="no image">`}
      <div class="body">
        <div class="title">${esc(cam.title)}</div>
        <div class="chips">
          <span class="chip">${fmt(cam.distance_km, 1, " km away")}</span>
          <span class="chip ${ageClass(cam.age_minutes)}">${ageText(cam.age_minutes)}</span>
          ${cam.city ? `<span class="chip">${esc(cam.city)}</span>` : ""}
        </div>
        ${ai}
        <div class="attr">${esc(cam.attribution || cam.provider)}${detail ? ` · <a href="${esc(detail)}" target="_blank" rel="noopener">source</a>` : ""}${player ? ` · <a href="${esc(player)}" target="_blank" rel="noopener">timelapse</a>` : ""}</div>
      </div></div>`;
  }

  // ---------- actions ----------
  let inflight = 0;
  async function loadConditions(params) {
    const my = ++inflight;
    reportEl.innerHTML = $("#tpl-loading").innerHTML;
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null));
    try {
      const r = await api(`/api/conditions?${qs}`);
      if (my !== inflight) return; // a newer request superseded this one
      renderReport(r);
      drawOnMap(r);
      history.replaceState(null, "", `?${qs}`);
    } catch (e) {
      if (my !== inflight) return;
      reportEl.innerHTML = `<div class="error">${esc(e.message)}</div>`;
    }
  }

  // search + suggestions
  const input = $("#search-input"), sugg = $("#suggestions");
  let suggTimer = null, suggItems = [];
  input.addEventListener("input", () => {
    clearTimeout(suggTimer);
    const q = input.value.trim();
    if (q.length < 2) { sugg.hidden = true; return; }
    suggTimer = setTimeout(async () => {
      try {
        suggItems = await api(`/api/geocode?q=${encodeURIComponent(q)}`);
        sugg.innerHTML = suggItems.map((p, i) => `<li data-i="${i}">${esc(p.name)} <span class="attr">${esc([p.admin1, p.country].filter(Boolean).join(", "))}</span></li>`).join("");
        sugg.hidden = !suggItems.length;
      } catch { sugg.hidden = true; }
    }, 250);
  });
  sugg.addEventListener("click", (e) => {
    const li = e.target.closest("li");
    if (!li) return;
    const p = suggItems[Number(li.dataset.i)];
    sugg.hidden = true;
    input.value = p.name;
    loadConditions({ lat: p.latitude, lon: p.longitude, name: p.name });
  });
  document.addEventListener("click", (e) => { if (!e.target.closest(".search")) sugg.hidden = true; });
  $("#search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    sugg.hidden = true;
    const q = input.value.trim();
    if (q) loadConditions({ q });
  });
  $("#locate-btn").addEventListener("click", () => {
    if (!navigator.geolocation) return alert("Geolocation not available in this browser.");
    navigator.geolocation.getCurrentPosition(
      (pos) => loadConditions({ lat: pos.coords.latitude, lon: pos.coords.longitude, name: "My location" }),
      () => alert("Could not get your location."),
    );
  });

  // tabs
  document.querySelectorAll(".tab").forEach((btn) => btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b === btn));
    const tab = btn.dataset.tab;
    $("#tab-live").hidden = tab !== "live";
    $("#tab-analytics").hidden = tab !== "analytics";
    if (tab === "analytics") loadAnalytics();
    else if (map) setTimeout(() => map.invalidateSize(), 50);
  }));

  // ---------- analytics ----------
  async function loadAnalytics() {
    const body = $("#analytics-body");
    body.innerHTML = $("#tpl-loading").innerHTML;
    try {
      const a = await api("/api/analytics");
      const cov = a.coverage, lat = a.latency, fr = a.image_freshness;
      body.innerHTML = `
        <div class="card"><h3>Camera coverage</h3>
          <div class="kpis">${metric("≤10 km", pct(cov.share_with_camera_within_10km))}${metric("≤25 km", pct(cov.share_with_camera_within_25km))}${metric("No camera", pct(cov.share_with_no_camera))}</div>
          <p class="note">Share of ${cov.requests} requests with a camera within the distance. Median cameras per request: ${fmt(cov.median_cameras_per_request, 1)}.</p></div>
        <div class="card"><h3>Latency &amp; freshness</h3>
          <div class="kpis">${metric("p50 latency", fmt(lat.p50_ms, 0, " ms"))}${metric("p95 latency", fmt(lat.p95_ms, 0, " ms"))}${metric("p50 image age", fmt(fr.p50_min, 0, " min"))}</div>
          <p class="note">${pct(fr.share_older_than_60min)} of images shown were older than 60 min (n=${fr.n}).</p></div>
        ${cmCard("Camera AI vs airport station (METAR)", a.vision_vs_metar)}
        ${cmCard("Camera AI vs weather model", a.vision_vs_model)}
        ${cmCard("Weather model vs airport station", a.model_vs_metar)}
        <div class="card"><h3>Most requested places</h3><table><thead><tr><th>Place</th><th class="num">Requests</th><th class="num">Avg cams</th></tr></thead>
          <tbody>${a.top_places.map((p) => `<tr><td>${esc(p.place_name)} <span class="attr">${esc(p.country || "")}</span></td><td class="num">${p.requests}</td><td class="num">${p.avg_cameras}</td></tr>`).join("") || '<tr><td colspan="3">No data yet</td></tr>'}</tbody></table></div>`;
    } catch (e) {
      body.innerHTML = `<div class="error">${esc(e.message)}</div>`;
    }
  }

  function cmCard(title, m) {
    const classes = ["none", "rain", "snow"];
    const extra = m.share_unusable_or_unknown != null ? ` · ${pct(m.share_unusable_or_unknown)} of AI labels unusable/unknown` : "";
    return `<div class="card"><h3>${esc(title)}</h3>
      <table class="cm"><thead><tr><th>reference ↓ / predicted →</th>${classes.map((c) => `<th class="num">${c}</th>`).join("")}<th class="num">recall</th></tr></thead>
      <tbody>${classes.map((r) => `<tr><th>${r}</th>${classes.map((p) => `<td class="${r === p ? "hit" : ""}">${m.matrix[r][p]}</td>`).join("")}<td>${pct(m.per_class[r].recall)}</td></tr>`).join("")}
      <tr><th>precision</th>${classes.map((c) => `<td>${pct(m.per_class[c].precision)}</td>`).join("")}<td></td></tr></tbody></table>
      <p class="note">n=${m.n} · accuracy ${pct(m.accuracy)}${extra}</p></div>`;
  }
  $("#refresh-analytics").addEventListener("click", loadAnalytics);

  // ---------- boot ----------
  async function boot() {
    initMap();
    $("#quick-places").innerHTML = QUICK.map((q) => `<button data-q="${esc(q)}">${esc(q)}</button>`).join("");
    $("#quick-places").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { input.value = b.dataset.q; loadConditions({ q: b.dataset.q }); } });
    try {
      const h = await api("/api/health");
      const badge = $("#mode-badge");
      badge.textContent = h.mode === "demo" ? "DEMO DATA" : "LIVE";
      badge.classList.toggle("demo", h.mode === "demo");
      badge.title = Object.entries(h.providers).map(([k, v]) => `${k}: ${v}`).join("\n");
    } catch { /* ignore */ }
    const params = new URLSearchParams(location.search);
    if (params.get("q") || (params.get("lat") && params.get("lon"))) {
      loadConditions(Object.fromEntries(params));
      if (params.get("q")) input.value = params.get("q");
    }
  }
  boot();
})();
