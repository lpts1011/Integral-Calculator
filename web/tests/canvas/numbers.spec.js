// Numbers with their exact value, and angles in radians or degrees.
const {expect, test} = require("@playwright/test");
const SLOW = require("./slow.js");

const SOLVED = {timeout: 15_000 * SLOW};
const ready = async (page) => {
  await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", SOLVED);
  await page.waitForTimeout(100);
};
const answer = (page, number) => page.locator(".line").nth(number - 1).locator(".answer math-span, .answer math-div");
const latex = (page, number) => answer(page, number).evaluateAll((all) => all.map((one) => one.textContent).join(" "));

test("a number is exact = decimal, and RAD and DEG switch", async ({page}) => {
  const problems = [];
  page.on("pageerror", (error) => problems.push(String(error)));
  await page.goto("./");
  await ready(page);
  await page.keyboard.type("sin(pi/4)", {delay: 20});
  await expect.poll(() => latex(page, 1), SOLVED).toContain("\\frac{\\sqrt{2}}{2}\\approx0.7071067812");
  await page.evaluate(() => {
    const {sheet} = window;
    let last = sheet.lines[0];
    for (const text of ["\\sin\\left(30\\right)", "\\arctan\\left(1\\right)", "y=\\sin\\left(x\\right)",
      "\\int_0^{90}\\sin\\left(x\\right)dx", "\\frac{1}{3}+\\frac{1}{4}", "\\sqrt{8}"]) last = sheet.insert(last.id, text);
  });
  await expect.poll(() => latex(page, 3), SOLVED).toContain("\\frac{\\pi}{4}\\approx0.7853981634");
  await expect.poll(() => latex(page, 6), SOLVED).toContain("\\frac{7}{12}\\approx0.5833333333");
  const height = (x) => page.evaluate((at) => window.graph.curves[0]?.fn?.(at), x);
  await expect.poll(() => height(90), SOLVED).toBeCloseTo(Math.sin(90), 9);

  await page.locator("#angle").click();
  await expect(page.locator("#angle")).toHaveText("DEG");
  await expect.poll(() => latex(page, 2), SOLVED).toContain("\\frac{1}{2}=0.5");
  await expect.poll(() => latex(page, 3), SOLVED).toBe("=45");
  await expect.poll(() => height(90), SOLVED).toBeCloseTo(1, 9);
  await expect.poll(() => latex(page, 5), {timeout: 30_000 * SLOW}).toContain("\\frac{180}{\\pi}");
  await page.screenshot({path: "test-results/numbers.png"});

  // It is kept with the sheets.
  await page.waitForTimeout(600);
  await page.reload();
  await ready(page);
  await expect(page.locator("#angle")).toHaveText("DEG");
  await expect.poll(() => latex(page, 2), SOLVED).toContain("\\frac{1}{2}=0.5");
  // An integral from the calculator means radians.
  await page.evaluate(() => window.openIntegral({function: "sin(2*x)", filled: "sin(2*x)", lower: "0", upper: "1",
    resolvedLimits: ["0", "1"], variable: "x", values: {}}));
  await expect(page.locator("#angle")).toHaveText("RAD");
  await expect.poll(() => latex(page, 3), SOLVED).toContain("\\frac{\\pi}{4}");
  expect(problems).toEqual([]);
});
