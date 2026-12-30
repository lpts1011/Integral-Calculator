// Draws IntegralStudio.icns from icon.svg with the Chromium of IntegralCanvas's tests:
//     node icon/make_icon.cjs
const {execFileSync} = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {chromium} = require(path.resolve(
  __dirname, "../../IntegralCanvas/tests/page/node_modules/@playwright/test"));

(async () => {
  const svg = fs.readFileSync(path.join(__dirname, "icon.svg")).toString("base64");
  const folder = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "studio-icon-")), "Studio.iconset");
  fs.mkdirSync(folder);
  const browser = await chromium.launch();
  for (const size of [16, 32, 128, 256, 512]) {
    for (const scale of [1, 2]) {
      const wide = size * scale;
      const page = await browser.newPage({viewport: {width: wide, height: wide}});
      await page.setContent(`<style>body{margin:0}img{display:block;width:${wide}px}</style>`
        + `<img src="data:image/svg+xml;base64,${svg}">`);
      const name = `icon_${size}x${size}${scale === 2 ? "@2x" : ""}.png`;
      await page.screenshot({path: path.join(folder, name), omitBackground: true});
    }
  }
  await browser.close();
  execFileSync("iconutil", ["-c", "icns", folder, "-o", path.join(__dirname, "IntegralStudio.icns")]);
  fs.copyFileSync(path.join(folder, "icon_512x512.png"), path.join(__dirname, "icon.png"));
})();
