// Smoke tests for the built site: answers, queueing, errors, time limit,
// cancel, phone width and same-origin loading.
const {test, expect} = require("@playwright/test");

const ENGINE_START = {timeout: 120_000};

async function setField(page, id, ascii) {
  await page
    .locator(`#${id}`)
    .evaluate((field, value) => field.setValue(value, {format: "ascii-math"}), ascii);
}

// A field's ascii-math without spaces: MathLive writes "sin (x)" for \sin(x).
function fieldValue(page, id) {
  return page
    .locator(`#${id}`)
    .evaluate((field) => field.getValue("ascii-math").replace(/\s+/g, ""));
}

async function fill(page, {lower = "", upper = "", func = "", parameters = ""}) {
  await setField(page, "lower", lower);
  await setField(page, "upper", upper);
  await setField(page, "function", func);
  await setField(page, "parameters", parameters);
}

async function waitReady(page) {
  await expect(page.locator("#status")).toHaveText("Ready", ENGINE_START);
}

// Clicks Calculate and waits until the calculation and the graph are done.
async function calculate(page) {
  await page.locator("#calculate").click();
  await expect(page.locator("body")).toHaveAttribute("data-busy", "false", ENGINE_START);
  await waitReady(page);
}

function snapshot(page, frame) {
  return page.locator(`#${frame}`).evaluate((element) => {
    const data = element.contentWindow.resultWorkspace.snapshot();
    return data ? JSON.parse(JSON.stringify(data)) : null;
  });
}

async function exactLatex(page) {
  const data = await snapshot(page, "summary");
  return data && data.model.exact && data.model.exact.latex;
}

test("x squared", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await calculate(page);

  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
  const summary = await snapshot(page, "summary");
  expect(summary.model.elapsed).toBeGreaterThan(0);
  await expect(page.locator("#graph")).toBeVisible();
  expect(await page.locator("#graph").getAttribute("src")).toMatch(/^data:image\/svg\+xml/);
  const steps = await snapshot(page, "steps");
  expect(steps.part).toBe("steps");
  expect(steps.model.steps.length).toBeGreaterThanOrEqual(1);
  await expect(page.locator("#error")).toBeHidden();
});

test("indefinite example", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await page.locator("#examples").selectOption({label: "∫ sin(x) dx"});

  expect(await fieldValue(page, "function")).toBe("sin(x)");
  expect(await fieldValue(page, "lower")).toBe("");
  expect(await fieldValue(page, "upper")).toBe("");
  await expect(page.locator("#method")).toHaveValue("Auto");

  await calculate(page);
  expect(await exactLatex(page)).toContain("\\cos");
});

test("queued before ready", async ({page}) => {
  await page.goto("./", {waitUntil: "domcontentloaded"});
  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await expect(page.locator("#status")).not.toHaveText("Ready", {timeout: 1});
  await page.locator("#calculate").click();
  await expect(page.locator("#cancel")).toBeVisible();
  // Still loading: the press waits in the queue instead of calculating.
  await expect(page.locator("#status")).toHaveText(/^Loading/, {timeout: 1});

  await expect.poll(() => exactLatex(page), ENGINE_START).toBe("\\frac{1}{3}");
  await expect(page.locator("#error")).toBeHidden();
});

test("bad input", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "1", func: "sin("});
  await calculate(page);

  const error = page.locator("#error");
  await expect(error).toBeVisible();
  await expect(error).toContainText("Error in integration");
  await expect(page.locator("#status")).toHaveText("Ready");

  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await calculate(page);
  await expect(error).toBeHidden();
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
});

test("cancel and time limit", async ({page}) => {
  await page.goto("./?exactLimit=1");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "1", func: "exp(-x^2)*sin(x)^3"});
  await calculate(page);

  // The exact attempt ran out of time, so the value is the numerical fallback.
  const summary = await snapshot(page, "summary");
  expect(summary.model.result.latex).toMatch(/^\\approx 0\.0975/);
  expect(summary.model.exact.latex).toBeUndefined();
  expect(summary.model.elapsed).toBeGreaterThanOrEqual(1);
  await expect(page.locator("#error")).toBeHidden();

  // A second run, cancelled while busy.
  await page.locator("#calculate").click();
  const cancel = page.locator("#cancel");
  await expect(cancel).toBeVisible();
  await cancel.click();
  await expect(page.locator("#status")).toHaveText("Cancelled", {timeout: 1000});
  await expect(cancel).toBeHidden();

  // The promoted spare takes the next calculation.
  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
});

test.describe("phone width", () => {
  test.use({viewport: {width: 375, height: 812}, isMobile: true, hasTouch: true});

  test("no horizontal overflow and Calculate reachable", async ({page}) => {
    await page.goto("./");
    await waitReady(page);
    const fits = () => page.evaluate(() => document.documentElement.scrollWidth);
    expect(await fits()).toBeLessThanOrEqual(375);

    const button = page.locator("#calculate");
    await button.scrollIntoViewIfNeeded();
    await expect(button).toBeInViewport();

    // Still no overflow once a result, steps and graph are shown.
    await fill(page, {lower: "0", upper: "1", func: "x^2"});
    await calculate(page);
    expect(await exactLatex(page)).toBe("\\frac{1}{3}");
    expect(await fits()).toBeLessThanOrEqual(375);
  });
});

test("no third-party requests", async ({page, context}) => {
  const urls = [];
  context.on("request", (request) => urls.push(request.url()));
  await page.goto("./");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");

  const origin = new URL(page.url()).origin;
  // The worker's own requests are seen too, so the check covers Pyodide.
  expect(urls.some((url) => url.endsWith("/pyodide/pyodide.asm.wasm"))).toBe(true);
  expect(urls.some((url) => url.includes("/pyodide/scipy-"))).toBe(true);
  // The graph is a data: URL, which is not a request to any host.
  const outside = urls.filter((url) => !url.startsWith("data:") && !url.startsWith(`${origin}/`));
  expect(outside).toEqual([]);
});
