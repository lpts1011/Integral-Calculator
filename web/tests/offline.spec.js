// The service worker: the site works offline after the first visit, and can be
// added to a phone's Home Screen.
const fs = require("node:fs");
const path = require("node:path");
const {test, expect} = require("@playwright/test");

const {calculate, exactLatex, fieldValue, fill, trackWorkers, waitReady} = require("./helpers");

// The other specs block the service worker (their route interception would be
// bypassed by it); this one needs it.
test.use({serviceWorkers: "allow"});

const SQUARE = {lower: "0", upper: "1", func: "x^2"};
const HARD = {lower: "0", upper: "1", func: "exp(-x^2)*sin(x)^3"};
const FIELD_IDS = ["upper", "lower", "function", "parameters"];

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

const fricasCache = () =>
  /FRICAS_CACHE = "(integral-studio-fricas-[0-9a-f]{8})"/.exec(fs.readFileSync(SCRIPT, "utf8"))[1];

// The shell cache's name: the version and the hash of the site's files.
function shellCache(text) {
  return `integral-studio-${swConstant("VERSION", text)}-${swConstant("SHELL_HASH", text)}`;
}

// The paths a cache holds, relative to the site.
function cacheKeys(page, name) {
  return page.evaluate(async (cacheName) => {
    const cache = await caches.open(cacheName);
    const base = new URL("./", location.href).href;
    return (await cache.keys()).map((request) => request.url.slice(base.length));
  }, name);
}

// The Pyodide cache's name: the pinned Pyodide version.
function pyodideCache(text) {
  return `integral-studio-pyodide-${swConstant("PYODIDE_VERSION", text)}`;
}

// What the page's caches hold, as paths relative to the site.
async function cached(page) {
  return [...(await cacheKeys(page, shellCache())), ...(await cacheKeys(page, pyodideCache()))];
}

async function fieldValues(page) {
  const values = {};
  for (const id of FIELD_IDS) values[id] = await fieldValue(page, id);
  return values;
}

// Serves the next release (sw.js changed by `change`), asks the service worker
// to update, and waits for the page to reload and be ready. A route cannot do
// this: Playwright does not intercept the service worker's script.
let released = null;  // The build's own sw.js while another release is served.
// Only after the test: to put it back earlier is one more release, for which the page reloads.
test.afterEach(() => {
  if (released !== null) fs.writeFileSync(SCRIPT, released);
  released = null;
});

async function nextRelease(page, change, during = async () => {}) {
  const original = fs.readFileSync(SCRIPT, "utf8");
  const updated = change(original);
  expect(updated).not.toBe(original);
  released = original;
  fs.writeFileSync(SCRIPT, updated);
  await page.evaluate(() => {
    window.__sameDocument = true;
  });
  await page.evaluate(() => navigator.serviceWorker.getRegistration().then((r) => r.update()));
  await during();
  await expect
    .poll(() => page.evaluate(() => window.__sameDocument).catch(() => "navigating"), {
      timeout: 120_000,
    })
    .not.toBe(true);
  await page.waitForLoadState("load");
  await waitReady(page);
  await controlled(page);
  return updated;
}

// A visit after the first, so the page was controlled when it loaded.
async function secondVisit(page, address = "/") {
  await page.goto(address);
  await waitReady(page);
  await controlled(page);
  await page.goto(address);
  await waitReady(page);
  await controlled(page);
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
    name: "Integral Studio",
    short_name: "Studio",
    start_url: "./",
    scope: "./",
    display: "standalone",
    background_color: "#c0c0c0",
    theme_color: "#c0c0c0",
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
  await expect(page.locator("meta[name=theme-color]")).toHaveAttribute("content", "#c0c0c0");
});

test("the cache is named after the version and the files, and nothing is left from others", async ({
  page,
}) => {
  await firstVisit(page);
  const {version} = await (await page.request.get("/version.json")).json();
  const names = await page.evaluate(() => caches.keys());
  expect(shellCache()).toMatch(new RegExp(`^integral-studio-${version.replace(/\./g, "\\.")}-[0-9a-f]{8}$`));
  // FriCAS has a cache of its own as soon as something has fetched it.
  expect(names.filter((name) => name !== fricasCache()).sort())
    .toEqual([shellCache(), pyodideCache()].sort());
  expect(pyodideCache()).toBe(`integral-studio-pyodide-${(await (await page.request.get("/version.json")).json()).pyodide}`);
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

test("an update keeps the Pyodide cache and the inputs, and reloads once", async ({page}) => {
  await firstVisit(page);
  await page.reload();
  await waitReady(page);
  await controlled(page);
  const before = await cacheKeys(page, pyodideCache());
  await page.evaluate(async (current) => {
    // Integral Calculator 8 was at this address. One like it elsewhere is not ours to delete.
    await (await caches.open("ic-8.0-12345678")).put("/index.html", new Response("version 8"));
    await (await caches.open("ic-7.9-12345678")).put(
      "https://other.example/index.html", new Response("another site"));
    // Integral Calculator Web on the same origin keeps its own copy.
    await (await caches.open("icweb-9.4-12345678")).put("/calculator.txt", new Response("other site"));
    await (await caches.open("integral-studio-old")).put("/old.txt", new Response("old"));
    await (await caches.open("integral-studio-pyodide-0.0.1")).put("/old.txt", new Response("old"));
    // Shows that the same pin keeps its cache whole, not refilled.
    await (await caches.open(current)).put(
      new URL("pyodide/marker.txt", location.href),
      new Response("kept")
    );
  }, pyodideCache());

  await fill(page, {lower: "0", upper: "2", func: "a*x^3", parameters: "a=2"});
  await page.locator("#more-options").click();
  await page.selectOption("#method", "Simpson");
  const typed = await fieldValues(page);
  expect(typed.function).toBe("a*x^3");

  const {version} = await (await page.request.get("/version.json")).json();
  const updated = await nextRelease(page, (text) => text.replace(`"${version}"`, '"9.9.9-test"'));

  const names = await page.evaluate(() => caches.keys());
  // The release did not change FriCAS, so its cache stays too.
  expect(names.sort()).toEqual([
    "ic-7.9-12345678", "icweb-9.4-12345678", shellCache(updated), pyodideCache(), fricasCache(),
  ].sort());
  expect(shellCache(updated)).toMatch(/^integral-studio-9\.9\.9-test-[0-9a-f]{8}$/);
  const after = await cacheKeys(page, pyodideCache());
  expect(after).toContain("pyodide/marker.txt");
  for (const key of before) expect(after).toContain(key);
  expect(await cacheKeys(page, shellCache(updated))).toContain("engine.zip");

  // The inputs came back, once, and nothing was calculated.
  expect(await fieldValues(page)).toEqual(typed);
  await expect(page.locator("#method")).toHaveValue("Simpson");
  await expect(page.locator("#options")).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.getItem("studio-update-inputs"))).toBeNull();
  await expect(page.locator("#status-detail")).toHaveText("");
});

test("a Pyodide pin bump starts a fresh Pyodide cache and waits for the calculation", async ({
  page,
}) => {
  await trackWorkers(page);
  // A short time limit, so the calculation times out and falls back while the
  // update installs.
  await secondVisit(page, "/?exactLimit=6");
  const oldPyodide = pyodideCache();
  await page.evaluate(async (current) => {
    await (await caches.open(current)).put(
      new URL("pyodide/marker.txt", location.href),
      new Response("old pin")
    );
    // Records, across the reload, whether the page was busy at each moment.
    const busy = () => document.body.dataset.busy;
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      sessionStorage.setItem("test-change-busy", busy());
    });
    addEventListener("beforeunload", () => {
      sessionStorage.setItem("test-unload-busy", busy());
      const data = document.getElementById("summary").contentWindow.resultWorkspace.snapshot();
      const result = data && data.model && data.model.result;
      sessionStorage.setItem("test-unload-result", (result && result.latex) || "");
    });
  }, oldPyodide);

  await fill(page, HARD);
  const typed = await fieldValues(page);
  await page.locator("#calculate").click();
  await expect(page.locator("body")).toHaveAttribute("data-busy", "true");

  const updated = await nextRelease(page, (text) =>
    text.replace(`const PYODIDE_VERSION = "${swConstant("PYODIDE_VERSION", text)}"`, 'const PYODIDE_VERSION = "0.0.0-test"')
  );
  const fresh = pyodideCache(updated);
  expect(fresh).toBe("integral-studio-pyodide-0.0.0-test");

  // The update arrived during the calculation, and the reload waited for its result.
  const stored = await page.evaluate(() => ({
    change: sessionStorage.getItem("test-change-busy"),
    unload: sessionStorage.getItem("test-unload-busy"),
    result: sessionStorage.getItem("test-unload-result"),
  }));
  expect(stored.change).toBe("true");
  expect(stored.unload).toBe("false");
  expect(stored.result).toMatch(/^\\approx 0\.0975/);
  expect(await fieldValues(page)).toEqual(typed);

  // The old Pyodide cache is gone, and the new one was filled afresh.
  const names = await page.evaluate(() => caches.keys());
  expect(names).toContain(fresh);
  expect(names).not.toContain(oldPyodide);
  expect(names.filter((name) => name.startsWith("integral-studio-pyodide-"))).toEqual([fresh]);
  const keys = await cacheKeys(page, fresh);
  expect(keys).not.toContain("pyodide/marker.txt");
  expect(keys).toContain("pyodide/pyodide.mjs");
  expect(keys).toContain("pyodide/pyodide.asm.wasm");
  expect(keys.some((key) => /^pyodide\/numpy-.*\.whl$/.test(key))).toBe(true);

  // The page still calculates from the new caches.
  await fill(page, SQUARE);
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
});

test("an offline Canvas can add a sheet and draw a Rust contour", async ({page,context}) => {
  await firstVisit(page);
  await context.setOffline(true);
  await page.goto("./?mode=canvas");
  const canvas = page.frameLocator("#canvas-view");
  await expect(canvas.locator("body")).toHaveAttribute("data-engine","ready");
  await canvas.locator("#add-sheet").click();
  await canvas.locator("math-field").first().click();
  await page.keyboard.type("x^2+y^2=9");
  await expect.poll(() => page.locator("#canvas-view").evaluate(({contentWindow:w}) =>
    [...w.graph.traces.values()][0]?.segments instanceof w.Float64Array)).toBe(true);
});
