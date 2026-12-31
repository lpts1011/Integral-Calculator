const {test, expect} = require("@playwright/test");
const {calculate, exactLatex, fieldValue, fill, setField, snapshot, waitReady} = require("./helpers");

test.beforeEach(async ({page}) => {
  await page.goto("./");
  await waitReady(page);
});

test("principal values accompany divergence in both workspaces and clear on the next result", async ({page}) => {
  await fill(page, {func:"1/x", lower:"-1", upper:"1"});
  await calculate(page);
  const summary = page.frameLocator("#summary");
  await expect(summary.locator("#pv-item")).toContainText("Cauchy principal value");
  await expect(summary.locator("#result")).toContainText("Divergent");
  expect((await snapshot(page, "summary")).model.principal_value.latex).toBe("0");
  const steps = page.frameLocator("#steps");
  await steps.getByRole("tab", {name:/Principal value/}).click();
  await expect(steps.locator("#steps")).toContainText("Let the gap shrink to 0");
  await page.locator("#transfer").click();
  const selected = () => page.locator("#canvas-view").evaluate(({contentWindow: w}) =>
    w.solver?.state(w.sheet.selected)?.result?.model?.principal_value?.latex);
  await expect.poll(selected).toBe("0");
  await page.locator("#integral-mode").click();
  await fill(page, {func:"1/x^2", lower:"-1", upper:"1"});
  await calculate(page);
  await expect(summary.locator("#pv-item")).toBeHidden();
  await expect(page.locator("#play")).toBeDisabled();
  await page.locator("#history").click();
  await expect(page.locator("#entries")).toContainText("Cauchy principal value: 0");
});

test("drag a bound, cancel, recalculate, and follow a reversed sweep", async ({page}) => {
  await fill(page, {func:"x", lower:"2", upper:"0"});
  await calculate(page);
  const lo = page.locator("#drag-lower"), hi = page.locator("#drag-upper");
  await expect(lo).toBeVisible();
  await page.selectOption("#speed", {label:"10×"});
  await page.locator("#play").click();
  const text = page.locator("#plot-readout");
  await expect(text).toContainText("Total: -2");
  const a = await lo.boundingBox(), b = await hi.boundingBox();
  const center = (a.x+b.x)/2 + a.width/2, y = a.y + a.height/2;
  await page.mouse.move(center, y);
  await expect(text).toContainText(/Area so far ≈ -1\.5/);
  const move = async () => {
    await page.mouse.move(a.x+a.width/2, y);
    await page.mouse.down();
    await page.mouse.move(center, y, {steps:5});
    await expect(text).toContainText("Area ≈");
  };
  await move();
  await page.keyboard.press("Escape");
  await page.mouse.up();
  expect(await fieldValue(page, "lower")).toBe("2");
  await move();
  await page.mouse.up();
  await waitReady(page);
  const lower = Number(await fieldValue(page, "lower"));
  expect(lower).toBeCloseTo(1, 1);
  expect(await exactLatex(page)).not.toBe("-2");
  await hi.press("ArrowRight");
  await waitReady(page);
  expect(Number(await fieldValue(page, "upper"))).toBeCloseTo(lower/100, 5);
  await setField(page, "function", "x+1");
  await expect(lo).toBeDisabled();
  await expect(page.locator("#copy")).toBeDisabled();
});

test("desktop shortcuts and copy formats keep exact, decimal and LaTeX separate", async ({page, context}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await fill(page, {func:"x^2", lower:"0", upper:"1"});
  await page.keyboard.press("Control+Enter");
  await waitReady(page);
  await page.locator("#copy").click();
  const dialog = page.locator("#copy-dialog");
  await expect(dialog.getByRole("button", {name:"Decimal"})).toContainText("0.333");
  await expect(dialog.getByRole("button", {name:"Exact answer"})).toContainText("1/3");
  await dialog.getByRole("button", {name:"LaTeX"}).click();
  await expect(dialog).toBeHidden();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("\\frac{1}{3}");
  await page.keyboard.press("Control+Shift+m");
  await expect(page.locator("#engine")).toBeVisible();
  await fill(page, {func:"x"});
  await calculate(page);
  await page.locator("#copy").click();
  await expect(dialog.getByRole("button", {name:"Exact answer"})).toContainText("+ C");
  await expect(dialog.getByRole("button", {name:"Decimal"})).toHaveCount(0);
});

test("narrow window, symbolic bound, and copying when clipboard access is denied", async ({page}) => {
  await page.setViewportSize({width:640, height:812});
  await fill(page, {func:"x", lower:"0", upper:"b", parameters:"b=2"});
  await calculate(page);
  await page.locator("#drag-lower").press("ArrowRight");
  await waitReady(page);
  expect(await fieldValue(page, "upper")).toBe("b");
  expect(await fieldValue(page, "lower")).toBe("0.02");
  await expect(page.locator("#play")).toBeEnabled();
  await page.evaluate(() => Object.defineProperty(navigator, "clipboard", {value: undefined}));
  await page.locator("#copy").click();
  await page.getByRole("button", {name:"Decimal"}).click();
  await expect(page.locator("#copy-tip")).toBeVisible();
  expect(Number(await page.locator("#copy-value").inputValue())).toBeCloseTo(1.9998, 7);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(640);
});
