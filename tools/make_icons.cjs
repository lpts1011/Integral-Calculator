// Draws the PNG icons from web/icons/icon.svg with the tests' Chromium:
//     node tools/make_icons.cjs
const fs = require("node:fs");
const path = require("node:path");
const root = path.resolve(__dirname, "..");
const {chromium} = require(path.join(root, "tests/page/node_modules/@playwright/test"));

(async () => {
  const icons = path.join(root, "web/icons");
  const svg = fs.readFileSync(path.join(icons, "icon.svg")).toString("base64");
  const browser = await chromium.launch();
  for (const size of [32, 180, 512]) {
    const page = await browser.newPage({viewport: {width: size, height: size}});
    await page.setContent(`<style>body{margin:0}img{display:block;width:${size}px}</style>`
      + `<img src="data:image/svg+xml;base64,${svg}">`);
    await page.screenshot({path: path.join(icons, `icon-${size}.png`)});
  }
  await browser.close();
})();
