# Roadmap: what else would add value

Ranked by **user value ÷ effort**. ✅ = shipped in v0.2.

| # | Feature | Why users care | Effort | Status |
|---|---|---|---|---|
| 1 | 24 h + 7-day forecast, sunrise/sunset | "Now" alone isn't enough to plan | S | ✅ |
| 2 | Saved places + recent searches | Most people check the same 3-5 places | S | ✅ |
| 3 | Air quality + UV | Health and outdoor planning | S | ✅ |
| 4 | Rain radar map | Shows rain moving in, not just "now" | S | ✅ |
| 5 | Installable app (PWA + APK), offline last report | Home-screen access | M | ✅ |
| 6 | Plain-language tips (umbrella, coat, UV, AQI) | Answers "what do I do?" | S | ✅ |
| 7 | Units, dark mode, share link | Basic polish | S | ✅ |
| 8 | **Radar animation** (last 2 h loop + next 30 min) | Very engaging; data already on the map | S | next |
| 9 | **Webcam timelapse player** (today's day-loop in-app) | Watch the weather change; Windy provides it | S | next |
| 10 | **Severe-weather alerts** (MeteoAlarm EU, NWS US) | Safety; strong reason to open the app | M | |
| 11 | **Push notifications** for saved places ("Rain in 30 min at Home", "Snow started in Zermatt") | Retention; needs a small server + Capacitor push | M | |
| 12 | **More webcam sources** (US 511 traffic cams, national parks, ski resorts) | Coverage is the main limit today | M | |
| 13 | **"Best time to go out"** score for the next 12 h (rain, wind, temp, UV, AQI) | One-glance decision | S | |
| 14 | **Compare places** side by side (e.g. 3 ski resorts) | Trip planning | S | |
| 15 | **Home-screen widget** (Android) | Glanceable | M | |
| 16 | **Snow report mode** for ski areas: fresh snow 24/72 h, snow depth, summit cams | Strong niche audience | M | |
| 17 | **Community photo check-ins** ("It's actually hailing here") | Fills camera gaps; needs moderation | L | |
| 18 | **Camera-AI history chart** per camera (rain/snow timeline from logged labels) | Analyst-friendly; uses the existing log | S | |
| 19 | **Model accuracy dashboard** vs METAR per region/season | Shows where to trust the forecast | M | |

## Metrics to watch once it's live
- **Coverage:** share of lookups with a camera within 10 / 25 km, by country (Insights tab). This decides which webcam sources to add next.
- **Retention:** share of users with at least 1 saved place, and 7-day return rate (add privacy-friendly analytics, e.g. Plausible).
- **Speed:** p95 time to first render. Target under 1.5 s on 4G (direct mode makes 3 parallel calls).
- **Quality:** camera-AI recall for rain and snow vs METAR. Turn the AI off for a region where it falls below ~70%.
