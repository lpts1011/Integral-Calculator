// The service worker: the site works offline after the first visit, and can be
// added to a phone's Home Screen.
const fs = require("node:fs");
const path = require("node:path");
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

const SCRIPT = path.join(__dirname, "..", "dist", "sw.js");

// A constant the build wrote into dist/sw.js.
function swConstant(name, text = fs.readFileSync(SCRIPT, "utf8")) {
  return new RegExp(`const ${name} = "([^"]+)";`).exec(text)[1];
}

// The shell cache's name: the version and the hash of the site's files.
function shellCache(text) {
  return `ic-${swConstant("VERSION", text)}-${swConstant("SHELL_HASH", text)}`;
}

// The paths a cache holds, relative to the site.
function cacheKeys(page, name) {
  return page.evaluate(async (cacheName) => {
    const cache = await caches.open(cacheName);
    const base = new URL("./", location.href).href;
    return (await cache.keys()).map((request) => request.url.slice(base.length));
  }, name);
}

// What the page's cache holds, as paths relative to the site.
function cached(page) {
  return cacheKeys(page, shellCache());
}

async function firstVisit(page) {
  await trackWorkers(page);
  await page.goto("/");
  await waitReady(page);
  await fill(page, SQUARE);
  await calculate(page);
  await expect.poll(() => exactLatex(page)).toBe("\\frac{1}{3}");
  // The graph needs scipy and matplotlib, so these are cached by now.
  await expect(page.locator("#graph")).toBeVisible();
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

test("the cache is named after the version and the files, and nothing is left from others", async ({
  page,
}) => {
  await firstVisit(page);
  const {version} = await (await page.request.get("/version.json")).json();
  const names = await page.evaluate(() => caches.keys());
  expect(shellCache()).toMatch(new RegExp(`^ic-${version.replace(/\./g, "\\.")}-[0-9a-f]{8}$`));
  expect(names).toEqual([shellCache()]);
});

test("the cache holds the shell, Pyodide's start-up files and the lazy wheels", async ({page}) => {
  await firstVisit(page);
  const keys = await cached(page);
  for (const name of [
    "engine.zip",
    "pyodide/pyodide.asm.wasm",
    "pyodide/pyodide.mjs",
    "pyodide/pyodide-lock.json",
    "mathlive.min.js",
    "results.html",
    "theme.css",
    "version.json",
  ]) {
    expect(keys).toContain(name);
  }
  const has = (pattern) => keys.some((key) => pattern.test(key));
  expect(has(/^pyodide\/numpy-.*\.whl$/)).toBe(true);
  expect(has(/^pyodide\/mpmath-.*\.whl$/)).toBe(true);
  expect(has(/^fonts\/.+\.woff2$/)).toBe(true);
  expect(has(/^pyodide\/scipy-.*\.whl$/)).toBe(true);
  expect(has(/^pyodide\/matplotlib-.*\.whl$/)).toBe(true);
});

test("the first visit is not reloaded when the service worker takes over", async ({page}) => {
  await page.goto("/");
  await page.evaluate(() => {
    window.__sameDocument = true;
  });
  await controlled(page);
  await page.waitForTimeout(1500);
  expect(await page.evaluate(() => window.__sameDocument)).toBe(true);
});

test("an update replaces the old cache, keeps the wheels, and reloads once", async ({page}) => {
  await firstVisit(page);
  const before = await cached(page);
  // A visit after the first, so the page was controlled when it loaded.
  await page.reload();
  await waitReady(page);
  await controlled(page);
  const {version} = await (await page.request.get("/version.json")).json();
  await page.evaluate(async () => {
    const old = await caches.open("ic-old");
    await old.put("/old.txt", new Response("old"));
    // A core file that changed in the new release must not be inherited.
    await old.put(new URL("pyodide/pyodide.mjs", location.href), new Response("STALE"));
  });
  expect(await page.evaluate(() => caches.keys())).toContain("ic-old");

  // The next release: the same site with another version in sw.js. (A route
  // cannot do this: Playwright does not intercept the service worker's script.)
  const script = SCRIPT;
  const original = fs.readFileSync(script, "utf8");
  const updated = original.replace(`"${version}"`, '"9.9.9-test"');
  const next = shellCache(updated);
  fs.writeFileSync(script, updated);
  try {
    await page.evaluate(() => {
      window.__sameDocument = true;
      window.__navigations = 0;
    });
    await page.evaluate(() => navigator.serviceWorker.getRegistration().then((r) => r.update()));
    await expect
      .poll(() => page.evaluate(() => window.__sameDocument).catch(() => "navigating"), {
        timeout: 60_000,
      })
      .not.toBe(true);
    await page.waitForLoadState("load");
    await waitReady(page);
    await controlled(page);
    expect(await page.evaluate(() => caches.keys())).toEqual([next]);
    const cache = await cacheKeys(page, next);
    // The wheels were inherited, and the start-up files are all there.
    for (const key of before.filter((name) => /^pyodide\/.*\.whl$/.test(name))) {
      expect(cache).toContain(key);
    }
    expect(cache).toContain("pyodide/pyodide.mjs");
    const core = await page.evaluate(async (name) => {
      const c = await caches.open(name);
      return (await c.match(new URL("pyodide/pyodide.mjs", location.href))).text();
    }, next);
    expect(core).not.toBe("STALE");
    expect(cache).toContain("engine.zip");
  } finally {
    fs.writeFileSync(script, original);
  }
});
