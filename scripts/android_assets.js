// Regenerates Android launcher icons and splash screens from frontend/icons/icon.svg.
//   node scripts/android_assets.js      (needs Playwright; run after `npx cap add android`)
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const RES = path.join(ROOT, "android/app/src/main/res");
const svg = fs.readFileSync(path.join(ROOT, "frontend/icons/icon.svg"), "utf8");
const DENS = { mdpi: 1, hdpi: 1.5, xhdpi: 2, xxhdpi: 3, xxxhdpi: 4 };

function pngSize(file) {
  const b = fs.readFileSync(file);
  return [b.readUInt32BE(16), b.readUInt32BE(20)];
}

(async () => {
  const browser = await chromium.launch();
  const render = async (file, w, h, inner, bg) => {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    await page.setContent(`<html><body style="margin:0;width:${w}px;height:${h}px;display:grid;place-items:center;background:${bg}">${svg.replace("<svg ", `<svg width="${inner}" height="${inner}" `)}</body></html>`);
    await page.screenshot({ path: file, omitBackground: bg === "transparent" });
    await page.close();
  };
  for (const [d, k] of Object.entries(DENS)) {
    const dir = path.join(RES, `mipmap-${d}`);
    const s = Math.round(48 * k), f = Math.round(108 * k);
    await render(path.join(dir, "ic_launcher.png"), s, s, s, "transparent");
    await render(path.join(dir, "ic_launcher_round.png"), s, s, s, "transparent");
    await render(path.join(dir, "ic_launcher_foreground.png"), f, f, Math.round(f * 0.62), "transparent");
  }
  const bgXml = path.join(RES, "values/ic_launcher_background.xml");
  if (fs.existsSync(bgXml)) fs.writeFileSync(bgXml, fs.readFileSync(bgXml, "utf8").replace(/#[0-9A-Fa-f]{6}/, "#0B3B66"));
  for (const dir of fs.readdirSync(RES).filter((d) => d.startsWith("drawable"))) {
    const file = path.join(RES, dir, "splash.png");
    if (!fs.existsSync(file)) continue;
    const [w, h] = pngSize(file);
    await render(file, w, h, Math.round(Math.min(w, h) * 0.32), "#0b3b66");
  }
  await browser.close();
  console.log("android icons + splash regenerated");
})();
