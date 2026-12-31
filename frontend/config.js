/* Runtime config. The static build (scripts/build_static.py) rewrites this file.
   engine: "auto"   -> use the Python server if /api/health answers, else call public APIs from the browser
           "server" -> always use the Python server (/api/*)
           "direct" -> browser-only (GitHub Pages, Android app): Open-Meteo + Windy straight from the device
   windyKey: optional default Windy Webcams key for direct mode (users can also set their own in Settings). */
window.APP_CONFIG = { engine: "auto", windyKey: "" };
