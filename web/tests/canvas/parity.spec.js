// What Integral Calculator can read and show, and this page once could not.
const {expect, test} = require("@playwright/test");

test.use({baseURL: "http://127.0.0.1:8798/"});

let problems;
const SOLVED = {timeout: 15_000};

test.beforeEach(async ({page}) => {
  problems = [];
  page.on("pageerror", (error) => problems.push(String(error)));
  await page.goto("/");
  await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", SOLVED);
  await page.waitForTimeout(100);
});
test.afterEach(() => expect(problems).toEqual([]));

async function integral(page, ...parts) {
  await page.keyboard.type("int");
  for (const [i, text] of parts.entries()) {
    if (text) await page.keyboard.type(text);
    if (i < 3) await page.keyboard.press("Tab");
  }
}
const exact = (page) => page.evaluate(() =>
  window.solver.state(window.sheet.lines[0].id)?.result?.model.exact.latex);

test("x is a constant with a slider when the integral is over t", async ({page}) => {
  await integral(page, "0", "1", "t x", "t");
  await page.locator(".message").getByRole("button", {name: "Add a slider"}).click(SOLVED);
  await expect.poll(() => exact(page), SOLVED).toBe("\\frac{1}{2}");
  const slider = page.getByRole("slider", {name: "Value of x"});
  await slider.evaluate((input) => {
    input.value = "3";
    input.dispatchEvent(new Event("input"));
  });
  await expect(page.locator(".answer")).toHaveText("≈ 1.5");
  await slider.evaluate((input) => input.dispatchEvent(new Event("change")));
  await expect.poll(() => exact(page), SOLVED).toBe("\\frac{3}{2}");
  await page.reload();
  await expect.poll(() => exact(page), SOLVED).toBe("\\frac{3}{2}");
  await expect(page.getByText("x = 3")).toBeVisible();
});

test("a function in pieces", async ({page}) => {
  await integral(page, "0", "2", "Piecewise((x,x<1),(1,True))");
  await expect.poll(() => exact(page), SOLVED).toBe("\\frac{3}{2}");
  expect(await page.evaluate(() => [0.5, 3].map(window.graph.curves[0].fn))).toEqual([0.5, 1]);
});

test("a fixed rule says how many pieces of which size it used", async ({page}) => {
  await integral(page, "0", "1", "x^2");
  await expect.poll(() => exact(page), SOLVED).toBe("\\frac{1}{3}");
  await page.getByLabel("Method:").selectOption("Rectangle");
  await page.getByLabel("Step Δx:").fill("0.25");
  await page.keyboard.press("Enter");
  await expect(page.locator(".about")).toContainText("n = 4, Δx = 0.25", SOLVED);
});
