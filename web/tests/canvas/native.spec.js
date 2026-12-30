// The page with Integral Calculator's own engine: SymPy, Rubi, FriCAS and Giac.
const {expect, test} = require("@playwright/test");

test.use({baseURL: "http://127.0.0.1:8798/"});

let problems;
const SOLVED = {timeout: 15_000};

test.beforeEach(async ({page}) => {
  problems = [];
  page.on("pageerror", (error) => problems.push(String(error)));
  await page.goto("/");
  await expect(page.locator("#engine")).toHaveText("Engine: Integral Calculator", SOLVED);
  await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", SOLVED);
  await page.waitForTimeout(100);
});
test.afterEach(() => expect(problems).toEqual([]));

async function integral(page, ...parts) {
  await page.keyboard.type("int");
  for (const text of parts) {
    if (text) await page.keyboard.type(text);
    await page.keyboard.press("Tab");
  }
}

const answer = (page, line = 1) => page.locator(".line").nth(line - 1).locator(".answer");

test("FriCAS checks a definite integral", async ({page}) => {
  await integral(page, "0", "1", "x^2");
  await expect(answer(page)).toContainText("FriCAS agrees", SOLVED);
  await expect(page.locator("#steps .step").first()).toBeVisible();
});

test("an integral that the browser cannot solve", async ({page}) => {
  await integral(page, "", "", "sqrt(tan(x))");
  await expect.poll(() => page.evaluate(() =>
    window.solver.state(window.sheet.lines[0].id)?.result?.model.exact.latex), SOLVED).toContain("log");
  expect(await page.evaluate(() => window.graph.curves.length)).toBe(2);
});

test("the principal value stands under Divergent", async ({page}) => {
  await integral(page, "-1", "1", "1/x");
  await expect(answer(page)).toContainText("Divergent", SOLVED);
  await expect(answer(page).locator("math-span")).toHaveCount(1);
  await expect(answer(page)).toContainText("symmetric gap around each pole");
});

test("one engine can be chosen, and all four are compared", async ({page}) => {
  await integral(page, "0", "1", "x e^x");
  await expect(answer(page)).toContainText("FriCAS agrees", SOLVED);
  await expect(page.getByLabel("Engine:").locator("option")).toHaveCount(5);
  await page.getByLabel("Engine:").selectOption("giac");
  await expect(answer(page)).toContainText("✓ Giac (KhiCAS) · checked numerically", SOLVED);
  await page.getByRole("button", {name: "Compare Engines"}).click();
  await expect(page.locator(".comparison tr")).toHaveCount(5, SOLVED);
  await expect(page.locator(".comparison")).toContainText("4 engines agree");
});

test("Cancel stops the engine, and the next integral is solved", async ({page}) => {
  await integral(page, "0", "1", "sin(x^3)ln(x)e^(x^2)");
  await answer(page).getByRole("button", {name: "Cancel"}).click(SOLVED);
  await expect(answer(page)).toContainText("Cancelled.");
  await page.getByRole("button", {name: "Add a line"}).click();
  await integral(page, "0", "2", "x");
  await expect(answer(page, 2)).toContainText("FriCAS agrees", SOLVED);
});
