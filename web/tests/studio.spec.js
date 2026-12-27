const {test, expect} = require("@playwright/test");
const {calculate, exactLatex, fill, fieldValue, waitReady} = require("./helpers");

const sheet = (page) => page.frameLocator("#canvas-view");
const selected = (page) => page.locator("#canvas-view").evaluate(({contentWindow: w}) =>
  w.solver?.state(w.sheet.selected)?.result?.model?.exact?.latex);

test("a conflicting slider keeps its value and both limits transfer with the function", async ({page, baseURL}) => {
  const calls = [];
  page.on("request", (req) => {
    const url = new URL(req.url());
    if (!["GET", "HEAD"].includes(req.method()) || url.origin !== new URL(baseURL).origin
        || url.pathname.startsWith("/desktop/")) calls.push([req.method(), req.url()]);
  });
  await page.goto("./?mode=canvas");
  const c = sheet(page);
  await expect(c.locator("body")).toHaveAttribute("data-engine", "ready");
  await c.locator(".line math-field").first().click();
  await page.keyboard.type("a=2", {delay: 50});
  await expect(c.locator(".line input[type=range]:visible").first()).toHaveValue("2");
  await page.locator("#integral-mode").click();
  await waitReady(page);
  await fill(page, {func:"a*x", lower:"0", upper:"a", parameters:"a=5"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{125}{2}");
  await page.locator("#transfer").click();
  await expect.poll(() => selected(page)).toBe("\\frac{125}{2}");
  await expect(c.locator(".line input[type=range]:visible").first()).toHaveValue("2");
  await page.locator("#transfer").click();
  await waitReady(page);
  expect(await fieldValue(page, "upper")).toBe("5");
  expect(await exactLatex(page)).toBe("\\frac{125}{2}");
  await page.locator("#transfer").click();
  await expect(c.locator(".line")).toHaveCount(2);
  await page.keyboard.press("Control+Shift+g");
  await expect(c.locator("body")).toHaveClass(/graph-only/);
  expect(calls).toEqual([]);
});

test("draft, previous input, history, animation and layout survive mode changes", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {func:"x^2", lower:"0", upper:"b", parameters:"b=3"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("9");
  await page.locator("#play").click();
  await expect(page.locator("#graph")).toHaveCSS("clip-path", /inset/);
  await page.locator("#play").click();
  await page.locator("#column-grip").press("ArrowRight");
  await page.locator("#reset").click();
  await page.locator("#restore").click();
  expect(await fieldValue(page, "upper")).toBe("b");
  await page.locator("#history").click();
  await page.locator("#entries [title='Toggle favorite']").click();
  await page.locator("#favorites").check();
  await page.locator("#search").fill("does not exist");
  await expect(page.locator("#entries")).toHaveText("No matches.");
  await page.locator("#search").fill("x");
  await page.locator("#entries [title='Open and calculate']").click();
  await waitReady(page);
  expect(await exactLatex(page)).toBe("9");
  await page.reload();
  await waitReady(page);
  expect(await fieldValue(page, "upper")).toBe("b");
  await expect(page.locator("#column-grip")).toHaveAttribute("aria-valuenow", "39");
  await page.locator("#history").click();
  await expect(page.locator("#entries [aria-pressed=true]")).toHaveCount(1);
});

test("Canvas opens from the shared offline cache and restores its sheet", async ({browser, baseURL}) => {
  const context = await browser.newContext({baseURL, serviceWorkers:"allow", viewport:{width:375,height:812}});
  try {
    const page = await context.newPage();
    await page.goto("./");
    await waitReady(page);
    await fill(page, {func:"x^2", lower:"0", upper:"1"});
    await calculate(page);
    await page.evaluate(async () => { await navigator.serviceWorker.ready; });
    await page.locator("#transfer").click();
    await expect.poll(() => selected(page)).toBe("\\frac{1}{3}");
    await page.locator("#integral-mode").click();
    await page.locator("#canvas-mode").click();
    await context.setOffline(true);
    await page.reload();
    await expect.poll(() => selected(page)).toBe("\\frac{1}{3}");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  } finally { await context.close(); }
});
