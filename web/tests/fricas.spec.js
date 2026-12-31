// FriCAS in the browser: its check of definite integrals, alone, compared, when it cannot
// be loaded, on a touch device and offline.
const {test, expect} = require("@playwright/test");
const {calculate, exactLatex, fill, snapshot, waitReady} = require("./helpers");

const verdict = async (page) => (await snapshot(page, "summary"))?.model?.fricas_check?.state;
const HALF_PI = {func: "1/(1+x^2)", lower: "0", upper: "1"};

const canvasState = (page) => page.locator("#canvas-view").evaluate(({contentWindow: w}) => {
  const state = w.solver?.state(w.sheet.selected);
  return state?.status === "done" ? state.fricas?.state : state?.status;
});

test("FriCAS checks a definite integral after the answer", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, HALF_PI);
  await calculate(page);
  await expect.poll(() => verdict(page)).toBe("agrees");
  const summary = page.frameLocator("#summary");
  await expect(summary.locator("#fricas-label")).toHaveText("FriCAS verification");
  await expect(summary.locator("#fricas")).toContainText("✓ FriCAS agrees");
  await fill(page, {func: "1/x", lower: "0", upper: "1"});
  await calculate(page);
  await expect.poll(() => verdict(page)).toBe("agrees_diverges");
  // An antiderivative has no such row, and neither has a chosen engine.
  await fill(page, {func: "x*e^x"});
  await calculate(page);
  await expect(summary.locator("#fricas-item")).toBeHidden();
});

test("FriCAS alone, and all four engines compared", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await page.locator("#more-options").click();
  await page.selectOption("#engine", "fricas");
  await fill(page, {func: "x^2", lower: "0", upper: "1"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
  await expect(page.locator("#status-detail")).toContainText("FriCAS");
  await expect(page.frameLocator("#summary").locator("#fricas-item")).toBeHidden();
  await page.locator("#compare").click();
  await expect(page.locator("#comparison"))
    .toContainText("4 engines agree (SymPy, Rubi rules, FriCAS, Giac).");
});

test("the first answer does not wait for FriCAS, and a new one does not wait for its check", async ({page}) => {
  let release;
  const held = new Promise((resolve) => { release = resolve; });
  await page.route("**/fricas/dist/*.gz", async (route) => {
    await held;
    await route.continue();
  });
  await page.goto("./");
  await waitReady(page);
  await fill(page, HALF_PI);
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{\\pi}{4}");
  expect(await verdict(page)).toBe("checking");
  await expect(page.locator("#calculate")).toBeEnabled();
  await fill(page, {func: "x^2", lower: "0", upper: "1"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
  release();
  await expect.poll(() => verdict(page)).toBe("agrees");
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
});

test("Cancel and a new calculation stop only the check, never the answer", async ({page}) => {
  // Hold back the questions to FriCAS once it is there.
  await page.addInitScript(() => {
    const post = Worker.prototype.postMessage;
    Worker.prototype.postMessage = function (message, ...rest) {
      if (message?.type === "fricas" && window.holdFricas) return;
      post.call(this, message, ...rest);
    };
  });
  await page.goto("./");
  await waitReady(page);
  await fill(page, HALF_PI);
  await calculate(page);
  await expect.poll(() => verdict(page)).toBe("agrees");
  await page.evaluate(() => { window.holdFricas = true; });
  const start = async (func) => {
    await fill(page, {func, lower: "0", upper: "1"});
    await page.locator("#calculate").click();
    await expect.poll(() => verdict(page)).toBe("checking");
    await expect(page.locator("#graph")).toBeVisible();
  };
  await start("x^2");
  await page.locator("#cancel").click();
  await expect(page.locator("#cancel")).toBeHidden();
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
  await expect(page.locator("#graph")).toBeVisible();
  expect(await verdict(page)).toBeUndefined();
  // The worker that was stopped had FriCAS: let the next one load it.
  await page.evaluate(() => { window.holdFricas = false; });
  await fill(page, {func: "x^3", lower: "0", upper: "1"});
  await calculate(page);
  await expect.poll(() => verdict(page)).toBe("agrees");
  await page.evaluate(() => { window.holdFricas = true; });
  await start("x^4");
  await page.evaluate(() => { window.holdFricas = false; });
  await fill(page, {func: "x^5", lower: "0", upper: "1"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{6}");
  await expect.poll(() => verdict(page)).toBe("agrees");
});

test("Reset during the check does not bring the old answer back", async ({page}) => {
  let release;
  const held = new Promise((resolve) => { release = resolve; });
  await page.route("**/fricas/dist/*.gz", async (route) => {
    await held;
    await route.continue();
  });
  await page.goto("./");
  await waitReady(page);
  // FriCAS would complete this answer.
  await fill(page, {func: "exp(-(x+1/x)^2)", lower: "1", upper: "2"});
  await calculate(page);
  expect(await verdict(page)).toBe("checking");
  await page.locator("#reset").click();
  release();
  await page.waitForTimeout(4000);
  const {model} = await snapshot(page, "summary");
  expect(model.has_result).toBe(false);
  expect(model.fricas_check).toBeUndefined();
  await expect(page.locator("#graph")).toBeHidden();
  await fill(page, HALF_PI);
  await calculate(page);
  await expect.poll(() => verdict(page)).toBe("agrees");
});

test("the calculator works when FriCAS cannot be loaded", async ({page}) => {
  await page.route("**/fricas/**", (route) => route.abort());
  await page.goto("./");
  await waitReady(page);
  await fill(page, {func: "x^2", lower: "0", upper: "1"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
  await expect(page.frameLocator("#summary").locator("#fricas-item")).toBeHidden();
  await page.locator("#more-options").click();
  await page.locator("#compare").click();
  await expect(page.locator("#comparison")).toContainText("3 engines agree (SymPy, Rubi rules, Giac).");
  await expect(page.locator("#comparison")).toContainText("unavailable");
});

test("FriCAS has answers that the others miss", async ({page}) => {
  const note = async () => (await snapshot(page, "summary"))?.model?.exact?.note_key;
  await page.goto("./");
  await waitReady(page);
  // A definite integral with only a number: its exact value follows, in the history too.
  await fill(page, {func: "exp(-(x+1/x)^2)", lower: "1", upper: "2"});
  await calculate(page);
  await expect.poll(note).toBe("fricas_note");
  // Too long for the row of exact results, so it stands in FriCAS's own.
  expect((await snapshot(page, "summary")).model.fricas_check.latex).toContain("erf");
  const saved = await page.evaluate(() => Object.values(localStorage).join());
  expect(saved).toContain("erf(");
  // Auto asks it when no other engine has an antiderivative.
  await fill(page, {func: "x/(e^x-1)"});
  await calculate(page);
  await expect(page.locator("#error")).toBeHidden();
  expect(await note()).toBe("fricas_note");
});

test("without memory for FriCAS the page goes on", async ({page}) => {
  // Every worker imports this file; there FriCAS finds no memory.
  await page.route("**/fricas/index.mjs", async (route) => {
    const response = await route.fetch();
    const body = `const real = WebAssembly.instantiate;
      WebAssembly.instantiate = (program, ...rest) => program instanceof WebAssembly.Module
        && WebAssembly.Module.exports(program).some(({name}) => name === "fri_boot")
        ? Promise.reject(new RangeError("could not allocate memory")) : real(program, ...rest);\n`;
    await route.fulfill({response, body: body.replace(/\n\s+/g, " ") + await response.text()});
  });
  await page.goto("./");
  await waitReady(page);
  await fill(page, HALF_PI);
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{\\pi}{4}");
  await expect.poll(() => verdict(page)).toBeUndefined();
  await fill(page, {func: "x^2", lower: "0", upper: "1"});
  await page.locator("#more-options").click();
  await page.locator("#compare").click();
  await expect(page.locator("#comparison")).toContainText("3 engines agree");
});

test("Canvas solves the other lines while FriCAS is still loading", async ({page}) => {
  let release;
  const held = new Promise((resolve) => { release = resolve; });
  await page.route("**/fricas/dist/*.gz", async (route) => {
    await held;
    await route.continue();
  });
  await page.goto("./?mode=canvas");
  const state = (latex) => page.locator("#canvas-view").evaluate(({contentWindow: w}, latex) => {
    const line = w.sheet?.lines.find((item) => item.latex.includes(latex));
    const found = line && w.solver?.state(line.id);
    return found?.status === "done" ? found.fricas?.state : found?.status;
  }, latex);
  const canvas = page.frameLocator("#canvas-view");
  await expect(canvas.locator("body")).toHaveAttribute("data-engine", "ready");
  await page.locator("#canvas-view").evaluate(({contentWindow: w}) => {
    const line = w.sheet.insert(w.sheet.lines[0].id, "\\int_0^1x^2\\,dx");
    w.sheet.insert(line.id, "\\int_0^1x^3\\,dx");
  });
  await expect.poll(() => state("x^2")).toBe("checking");
  await expect.poll(() => state("x^3")).toBe("checking");
  release();
  await expect.poll(() => state("x^2")).toBe("agrees");
  await expect.poll(() => state("x^3")).toBe("agrees");
});

test("Canvas has the check and the engine, and both modes have them offline", async ({browser, baseURL}) => {
  const context = await browser.newContext({baseURL, serviceWorkers: "allow"});
  try {
    const page = await context.newPage();
    await page.goto("./");
    await waitReady(page);
    await fill(page, HALF_PI);
    await calculate(page);
    await page.evaluate(async () => { await navigator.serviceWorker.ready; });
    // FriCAS is kept by a page that the service worker already serves: the second visit.
    await page.goto("./");
    await waitReady(page);
    await fill(page, HALF_PI);
    await calculate(page);
    await expect.poll(() => verdict(page)).toBe("agrees");
    await expect.poll(() => page.evaluate(async () => {
      const name = (await caches.keys()).find((key) => key.startsWith("integral-studio-fricas-"));
      return name ? (await (await caches.open(name)).keys()).length : 0;
    })).toBe(3);
    await context.setOffline(true);
    await page.goto("./");
    await waitReady(page);
    await fill(page, HALF_PI);
    await calculate(page);
    await expect.poll(() => verdict(page)).toBe("agrees");
    await page.locator("#transfer").click();
    await expect.poll(() => canvasState(page)).toBe("agrees");
    const canvas = page.frameLocator("#canvas-view");
    await expect(canvas.locator("body")).toContainText("✓ FriCAS agrees");
    await expect(canvas.locator('[data-part="engine"] option'))
      .toHaveText(["Auto (all, checked)", "SymPy", "Rubi rules", "FriCAS", "Giac"]);
  } finally {
    await context.close();
  }
});

test("a touch device loads FriCAS only when it is needed", async ({browser, baseURL}) => {
  const context = await browser.newContext(
    {baseURL, viewport: {width: 1024, height: 768}, hasTouch: true, isMobile: true});
  try {
    const page = await context.newPage();
    const loaded = [];
    page.on("request", (request) => {
      if (request.url().includes("/fricas/dist/")) loaded.push(request.url());
    });
    await page.goto("./");
    await waitReady(page);
    await fill(page, {func: "x*e^x"});
    await calculate(page);
    await page.waitForTimeout(2000);
    expect(loaded).toEqual([]);
    await fill(page, HALF_PI);
    await calculate(page);
    await expect.poll(() => verdict(page)).toBe("agrees");
    expect(loaded.length).toBeGreaterThan(0);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    expect(wide).toBeLessThanOrEqual(0);
  } finally {
    await context.close();
  }
});
