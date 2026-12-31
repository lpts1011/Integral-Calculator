// The numerical methods and the comparisons, as in Integral Calculator.
const {expect, test} = require("@playwright/test");
const SLOW = require("./slow.js");

let problems;
const SOLVED = {timeout: 15_000 * SLOW};

test.beforeEach(async ({page}) => {
  problems = [];
  page.on("pageerror", (error) => problems.push(String(error)));
  await open(page);
});
test.afterEach(() => expect(problems).toEqual([]));

async function open(page) {
  await page.goto("./");
  await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", SOLVED);
  await page.waitForTimeout(100);
}

async function integral(page, ...parts) {
  await page.keyboard.type("int");
  for (const text of parts) {
    if (text) await page.keyboard.type(text);
    await page.keyboard.press("Tab");
  }
}

const state = (page) => page.evaluate(() => {
  const found = window.solver.state(window.sheet.lines[0].id);
  return {status: found?.status, method: found?.method, error: found?.error,
    exact: found?.result?.model.exact.latex, number: found?.result?.model.result.latex};
});
const chooser = (page) => page.getByLabel("Method:");

test("each method can be chosen, and Auto brings the exact form back", async ({page}) => {
  await integral(page, "0", "2", "x^2");
  await expect.poll(async () => (await state(page)).exact, SOLVED).toBe("\\frac{8}{3}");
  await expect(chooser(page).locator("option")).toHaveCount(11);
  await chooser(page).selectOption("Trapezoidal");
  await page.getByLabel("Step Δx:").fill("0.5");
  await page.keyboard.press("Enter");
  // Four trapezoids: 2.75.
  await expect.poll(async () => (await state(page)).number, SOLVED).toContain("2.75");
  await expect(page.locator(".answer .note")).toHaveText("Method: Trapezoidal");
  await expect(page.locator(".about")).toContainText("Δx");
  expect(await page.evaluate(() => window.graph.curves[0].shapes.polygons.length)).toBe(4);
  await chooser(page).selectOption("Gaussian Quadrature");
  await expect(page.getByLabel("Step Δx:")).toBeHidden();
  await expect.poll(async () => (await state(page)).method, SOLVED).toBe("Gaussian Quadrature");
  await chooser(page).selectOption("Auto");
  await expect.poll(async () => (await state(page)).exact).toBe("\\frac{8}{3}");
  await expect(page.locator("#steps .step").first()).toBeVisible();
});

test("the method is kept with the line", async ({page}) => {
  // Python starts twice here, beside three other pages.
  test.setTimeout(60_000 * SLOW);
  await integral(page, "0", "1", "e^x");
  await expect(chooser(page)).toBeEnabled(SOLVED);
  await chooser(page).selectOption("Simpson");
  await expect.poll(async () => (await state(page)).method, SOLVED).toBe("Simpson");
  await page.reload();
  await expect.poll(async () => (await state(page)).method, {timeout: 35_000 * SLOW}).toBe("Simpson");
  await expect(chooser(page)).toHaveValue("Simpson");
  // A line without an integral has no methods.
  await page.getByRole("button", {name: "Add a line"}).click();
  await expect(page.locator("#method-bar")).toBeHidden();
});

test("the methods and the engines are compared", async ({page}) => {
  await integral(page, "0", "3", "sin(x)");
  await expect.poll(async () => (await state(page)).status, SOLVED).toBe("done");
  await page.getByRole("button", {name: "Compare methods"}).click();
  const rows = page.locator(".comparison tr");
  await expect(rows).toHaveCount(11, SOLVED);
  await expect(page.locator(".comparison")).toContainText("Most accurate");
  await expect(page.locator(".comparison")).toContainText("Monte Carlo");
  await page.getByRole("button", {name: "Compare engines"}).click();
  await expect(page.locator(".comparison th").first()).toHaveText("Engine", SOLVED);
  await page.getByLabel("Close the comparison").click();
  await expect(page.locator(".comparison")).toHaveCount(0);
  // Another integral does not keep the old table.
  await page.getByRole("button", {name: "Compare methods"}).click();
  await expect(rows).toHaveCount(11);
  await page.evaluate(() => {
    const field = document.querySelector("#lines math-field");
    field.setValue("\\int_0^1\\sin\\left(x\\right)\\,dx");
    window.sheet.edit(window.sheet.lines[0].id, field.value);
  });
  await expect(page.locator(".comparison")).toHaveCount(0);
});

test("without two finite limits only Auto is left", async ({page}) => {
  await integral(page, "0", "inf", "e^-x");
  await expect.poll(async () => (await state(page)).exact, SOLVED).toBe("1");
  await expect(chooser(page)).toBeDisabled();
  await expect(page.getByRole("button", {name: "Compare methods"})).toBeDisabled();
  await expect(page.getByRole("button", {name: "Compare engines"})).toBeEnabled();
});

test("a method that does not fit says why", async ({page}) => {
  await integral(page, "0", "1", "x^2");
  await expect(chooser(page)).toBeEnabled(SOLVED);
  await chooser(page).selectOption("Oscillatory Quadrature");
  await expect(page.locator(".answer .bad")).toContainText("sine or cosine factor", SOLVED);
});
