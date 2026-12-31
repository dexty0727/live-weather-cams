// Shared helpers: escaping, formatting, units, storage, weather codes, icons.
export const $ = (sel, el = document) => el.querySelector(sel);
export const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const safeUrl = (u) => {
  if (!u) return null;
  try { const url = new URL(u, location.href); return ["http:", "https:"].includes(url.protocol) ? url.href : null; } catch { return null; }
};

// ---- storage (never throws) ----
export const store = {
  get(key, fallback) { try { const v = localStorage.getItem("lwc:" + key); return v === null ? fallback : JSON.parse(v); } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem("lwc:" + key, JSON.stringify(value)); } catch { /* full or blocked */ } },
};

// ---- units ----
export const settings = () => ({ units: "metric", windyKey: "", ...store.get("settings", {}) });
const imperial = () => settings().units === "imperial";
const n = (v) => v === null || v === undefined || Number.isNaN(Number(v));
export const temp = (c, digits = 0) => n(c) ? "–" : imperial() ? `${(c * 9 / 5 + 32).toFixed(digits)}°` : `${Number(c).toFixed(digits)}°`;
export const tempUnit = () => (imperial() ? "°F" : "°C");
export const wind = (kmh) => n(kmh) ? "–" : imperial() ? `${Math.round(kmh / 1.609)} mph` : `${Math.round(kmh)} km/h`;
export const dist = (km, digits = 1) => n(km) ? "–" : imperial() ? `${(km / 1.609).toFixed(digits)} mi` : `${Number(km).toFixed(digits)} km`;
export const precip = (mm) => n(mm) ? "–" : imperial() ? `${(mm / 25.4).toFixed(2)} in` : `${Number(mm).toFixed(1)} mm`;
export const snowCm = (cm) => n(cm) ? "–" : imperial() ? `${(cm / 2.54).toFixed(1)} in` : `${Math.round(cm)} cm`;
export const num = (v, digits = 0, unit = "") => n(v) ? "–" : `${Number(v).toFixed(digits)}${unit}`;
export const pct = (v) => (n(v) ? "–" : `${Math.round(v * 100)}%`);
export const compass = (deg) => n(deg) ? "" : ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(deg / 45) % 8];
export const ageText = (min) => n(min) ? "age unknown" : min < 1 ? "just now" : min < 60 ? `${Math.round(min)} min ago` : min < 1440 ? `${(min / 60).toFixed(1)} h ago` : `${Math.round(min / 1440)} d ago`;
export const ageClass = (min) => n(min) ? "" : min <= 15 ? "good" : min <= 60 ? "warn" : "bad";
export const hhmm = (iso) => (iso && iso.length >= 16 ? iso.slice(11, 16) : "–");
export const weekday = (isoDate, i) => {
  if (i === 0) return "Today";
  const [y, m, d] = isoDate.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { weekday: "short" });
};

// ---- WMO weather codes (same table as app/wmo.py) ----
const W = {
  0: ["Clear sky", "none", "clear"], 1: ["Mainly clear", "none", "clear"], 2: ["Partly cloudy", "none", "partly_cloudy"],
  3: ["Overcast", "none", "overcast"], 45: ["Fog", "none", "fog"], 48: ["Depositing rime fog", "none", "fog"],
  51: ["Light drizzle", "rain", "overcast"], 53: ["Moderate drizzle", "rain", "overcast"], 55: ["Dense drizzle", "rain", "overcast"],
  56: ["Light freezing drizzle", "rain", "overcast"], 57: ["Dense freezing drizzle", "rain", "overcast"],
  61: ["Slight rain", "rain", "overcast"], 63: ["Moderate rain", "rain", "overcast"], 65: ["Heavy rain", "rain", "overcast"],
  66: ["Light freezing rain", "rain", "overcast"], 67: ["Heavy freezing rain", "rain", "overcast"],
  71: ["Slight snowfall", "snow", "overcast"], 73: ["Moderate snowfall", "snow", "overcast"], 75: ["Heavy snowfall", "snow", "overcast"],
  77: ["Snow grains", "snow", "overcast"], 80: ["Slight rain showers", "rain", "partly_cloudy"], 81: ["Moderate rain showers", "rain", "partly_cloudy"],
  82: ["Violent rain showers", "rain", "overcast"], 85: ["Slight snow showers", "snow", "partly_cloudy"], 86: ["Heavy snow showers", "snow", "overcast"],
  95: ["Thunderstorm", "rain", "overcast"], 96: ["Thunderstorm with slight hail", "rain", "overcast"], 99: ["Thunderstorm with heavy hail", "rain", "overcast"],
};
export const wmo = {
  describe: (c) => (c == null ? "Unknown" : (W[c] || [`Code ${c}`])[0]),
  precip: (c) => (c == null || !W[c] ? null : W[c][1]),
  sky: (c) => (c == null || !W[c] ? null : W[c][2]),
};

// ---- icons (inline SVG, drawn for this app) ----
const SUN = '<circle cx="24" cy="24" r="9" fill="#FDB813"/><g stroke="#FDB813" stroke-width="3" stroke-linecap="round"><path d="M24 5v5M24 38v5M5 24h5M38 24h5M10.6 10.6l3.5 3.5M33.9 33.9l3.5 3.5M10.6 37.4l3.5-3.5M33.9 14.1l3.5-3.5"/></g>';
const MOON = '<path d="M30 8a15 15 0 1 0 10 26A13 13 0 0 1 30 8z" fill="#C9D4F2"/>';
const CLOUD = (y = 0, fill = "#E3E9F0") => `<path transform="translate(0 ${y})" d="M14 36h21a8 8 0 0 0 0-16 11 11 0 0 0-21-2 9 9 0 0 0 0 18z" fill="${fill}" stroke="#9AA9B8" stroke-width="1.5"/>`;
const DROPS = '<g stroke="#3B82F6" stroke-width="3" stroke-linecap="round"><path d="M17 40l-2 5M25 40l-2 5M33 40l-2 5"/></g>';
const FLAKES = '<g fill="#7DD3FC"><circle cx="16" cy="43" r="2.4"/><circle cx="24" cy="45" r="2.4"/><circle cx="32" cy="43" r="2.4"/></g>';
const BOLT = '<path d="M25 34l-5 9h5l-3 7 9-11h-5l3-5z" fill="#FACC15"/>';
const FOG = '<g stroke="#9AA9B8" stroke-width="3" stroke-linecap="round"><path d="M9 30h30M12 36h26M9 42h30"/></g>';
export function icon(code, isDay = true, size = 40) {
  const sky = wmo.sky(code), p = wmo.precip(code);
  let body;
  if (code >= 95) body = CLOUD(-6, "#B8C4D0") + BOLT + DROPS;
  else if (p === "snow") body = CLOUD(-6) + FLAKES;
  else if (p === "rain") body = (sky === "partly_cloudy" ? `<g transform="translate(8 -6) scale(.7)">${isDay ? SUN : MOON}</g>` : "") + CLOUD(-6, "#CBD5E1") + DROPS;
  else if (sky === "fog") body = `<g transform="translate(0 -8)">${CLOUD(0)}</g>` + FOG;
  else if (sky === "overcast") body = CLOUD(0, "#CBD5E1");
  else if (sky === "partly_cloudy") body = `<g transform="translate(-4 -6) scale(.8)">${isDay ? SUN : MOON}</g>` + CLOUD(4);
  else body = isDay === false ? MOON : SUN;
  return `<svg class="wx-icon" viewBox="0 0 48 48" width="${size}" height="${size}" aria-hidden="true">${body}</svg>`;
}
export const STAR = (on) => `<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M12 2.8l2.8 5.8 6.4.9-4.6 4.5 1.1 6.3L12 17.3l-5.7 3 1.1-6.3L2.8 9.5l6.4-.9z" fill="${on ? "#FACC15" : "none"}" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>`;
