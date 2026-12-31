// Browser test of the standalone (GitHub Pages / Android) edition with every external API mocked.
//   python scripts/build_static.py && node tests/e2e/direct_mode.js [dist] [screenshot-dir]
const { chromium, devices } = require("playwright");
const http = require("http");
const fs = require("fs");
const path = require("path");

const dist = path.resolve(process.argv[2] || "dist");
const shots = process.argv[3];
const fx = (n) => fs.readFileSync(path.join(__dirname, "..", "fixtures", n), "utf8");
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json" };

const server = http.createServer((req, res) => {
  let p = decodeURIComponent(new URL(req.url, "http://x").pathname);
  if (p.endsWith("/")) p += "index.html";
  const file = path.join(dist, p);
  if (!file.startsWith(dist) || !fs.existsSync(file)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
  fs.createReadStream(file).pipe(res);
});

const assert = (cond, msg) => { if (!cond) { throw new Error("FAIL: " + msg); } console.log("ok -", msg); };

server.listen(0, async () => {
  const base = `http://localhost:${server.address().port}/`;
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ ...devices["Pixel 7"] });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  let windyHeader = null;
  const json = (body) => ({ status: 200, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body });
  await ctx.route("https://geocoding-api.open-meteo.com/**", (r) => r.fulfill(json(fx("geocoding.json"))));
  await ctx.route("https://api.open-meteo.com/**", (r) => r.fulfill(json(fx("open_meteo_forecast.json"))));
  await ctx.route("https://air-quality-api.open-meteo.com/**", (r) => r.fulfill(json(fx("air.json"))));
  await ctx.route("https://api.windy.com/**", (r) => { windyHeader = r.request().headers()["x-windy-api-key"]; r.fulfill(json(fx("windy.json"))); });
  await ctx.route("https://imgproxy.windy.com/**", (r) => r.fulfill({ status: 200, contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 9"><rect width="16" height="9" fill="#9bb"/></svg>' }));
  await ctx.route("https://api.rainviewer.com/**", (r) => r.fulfill(json('{"host":"https://tilecache.rainviewer.com","radar":{"past":[{"time":1798726800,"path":"/v2/radar/1"}]}}')));
  await ctx.route(/tile\.openstreetmap\.org|tilecache\.rainviewer\.com/, (r) => r.fulfill({ status: 204 }));

  try {
    await page.goto(base);
    await page.waitForSelector(".welcome");
    assert(true, "welcome screen shows on first visit");
    assert(!(await page.isVisible('.bottom-nav [data-tab="insights"]')), "Insights tab hidden without a server");

    // search -> suggestion -> report (no Windy key yet)
    await page.fill("#search-input", "Zerm");
    await page.waitForSelector("#suggestions li");
    await page.click("#suggestions li");
    await page.waitForSelector(".hero .temp-big");
    assert((await page.textContent(".hero .headline")).includes("Snowing"), "headline says Snowing");
    assert((await page.textContent(".temp-big")).trim() === "-6°", "temperature shown");
    assert((await page.textContent(".warnings")).includes("Windy Webcams key"), "asks for a Windy key");
    assert((await page.$$(".hour")).length === 2, "hourly strip rendered");
    assert((await page.$$(".day")).length === 2, "daily rows rendered");
    assert((await page.textContent(".metrics")).includes("Good"), "air quality category shown");

    // add Windy key -> cameras appear and key is sent as header
    await page.click('.bottom-nav [data-tab="settings"]');
    await page.fill("#windy-key", "TESTKEY");
    await page.click("#test-key");
    await page.waitForFunction(() => document.querySelector("#key-result").textContent.startsWith("Key works"));
    assert(true, "Test key button reports a working key");
    await page.click('#settings-form button[type="submit"]');
    await page.waitForSelector(".cam img");
    assert(windyHeader === "TESTKEY", "Windy key sent in x-windy-api-key header");
    assert((await page.$$(".cam")).length === 2, "two cameras shown (inactive one dropped)");
    if (shots) await page.screenshot({ path: path.join(shots, "direct-now.png"), fullPage: true });

    // imperial units
    await page.click('.bottom-nav [data-tab="settings"]');
    await page.check('input[name="units"][value="imperial"]');
    await page.click('.bottom-nav [data-tab="now"]');
    assert((await page.textContent(".temp-big")).trim() === "20°", "imperial converts -6.4 °C to 20 °F");

    // save + saved tab
    await page.click("#fav-btn");
    await page.click('.bottom-nav [data-tab="saved"]');
    await page.waitForSelector(".sc-temp");
    assert((await page.$$(".saved-card")).length === 1, "saved place listed with live summary");

    // map with radar
    await page.click('.bottom-nav [data-tab="map"]');
    await page.waitForFunction(() => document.querySelector("#radar-time").textContent.startsWith("Radar at"));
    assert(true, "rain radar layer loaded");

    // reload keeps last place
    await page.reload();
    await page.waitForSelector(".hero .temp-big");
    assert((await page.textContent(".hero h1")) === "Zermatt", "last place restored after reload");

    assert(errors.length === 0, "no page errors " + JSON.stringify(errors));
    console.log("\nall direct-mode checks passed");
  } catch (e) {
    console.error(e.message, errors);
    process.exitCode = 1;
  } finally {
    await browser.close();
    server.close();
  }
});
