// The service worker: the site works offline after the first visit, and can be
// added to a phone's Home Screen.
const {test, expect} = require("@playwright/test");

const {calculate, exactLatex, fill, trackWorkers, waitReady} = require("./helpers");

// The other specs block the service worker (their route interception would be
// bypassed by it); this one needs it.
test.use({serviceWorkers: "allow"});

const SQUARE = {lower: "0", upper: "1", func: "x^2"};

// Waits until the service worker is active and controls this page.
async function controlled(page) {
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.waitForFunction(() => Boolean(navigator.serviceWorker.controller));
}

async function firstVisit(page) {
  await trackWorkers(page);
  await page.goto("/");
  await waitReady(page);
  await fill(page, SQUARE);
  await calculate(page);
  await expect.poll(() => exactLatex(page)).toBe("\\frac{1}{3}");
  await controlled(page);
}

test("offline reload still calculates", async ({page, context}) => {
  await firstVisit(page);
  await context.setOffline(true);
  await page.reload();
  await waitReady(page);
  await fill(page, SQUARE);
  await calculate(page);
  await expect.poll(() => exactLatex(page)).toBe("\\frac{1}{3}");
});

test("offline reload with a query string and a graph", async ({page, context}) => {
  await firstVisit(page);
  await context.setOffline(true);
  await page.goto("/?exactLimit=1");
  await waitReady(page);
  await fill(page, SQUARE);
  await calculate(page);
  await expect(page.locator("#graph")).toBeVisible();
});

test("workers read Pyodide from the cache, not the network", async ({page, context}) => {
  await firstVisit(page);
  const served = [];
  context.on("response", (response) => {
    if (response.url().includes("/pyodide/")) {
      served.push({url: response.url(), sw: response.fromServiceWorker()});
    }
  });
  await page.reload();
  await waitReady(page);
  expect(served.length).toBeGreaterThan(0);
  expect(served.filter((entry) => !entry.sw)).toEqual([]);
});

test("manifest and icons", async ({page, request}) => {
  await page.goto("/");
  const href = await page.locator("link[rel=manifest]").getAttribute("href");
  const response = await request.get(new URL(href, page.url()).href);
  expect(response.ok()).toBe(true);
  const manifest = await response.json();
  expect(manifest).toMatchObject({
    name: "Integral Calculator",
    short_name: "Integrals",
    start_url: "./",
    scope: "./",
    display: "standalone",
    background_color: "#ece9d8",
    theme_color: "#ece9d8",
  });
  const sizes = manifest.icons.map((icon) => icon.sizes).sort();
  expect(sizes).toEqual(["192x192", "512x512"]);
  for (const icon of manifest.icons) {
    expect((await request.get(new URL(icon.src, page.url()).href)).status()).toBe(200);
  }
  const touch = await page.locator("link[rel=apple-touch-icon]").getAttribute("href");
  expect((await request.get(new URL(touch, page.url()).href)).status()).toBe(200);
  await expect(page.locator("meta[name=apple-mobile-web-app-capable]")).toHaveAttribute(
    "content",
    "yes"
  );
  await expect(page.locator("meta[name=theme-color]")).toHaveAttribute("content", "#ece9d8");
});

test("the cache is named after the version and nothing is left from others", async ({page}) => {
  await firstVisit(page);
  const {version} = await (await page.request.get("/version.json")).json();
  const names = await page.evaluate(() => caches.keys());
  expect(names).toEqual([`ic-${version}`]);
});
