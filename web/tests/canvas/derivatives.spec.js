// d/dx (...) and f'(x): typing them, their curves, and what stands under the line.
const {expect, test} = require("@playwright/test");
const SLOW = require("./slow.js");

const SOLVED = {timeout: 15_000 * SLOW};
let problems;

test.beforeEach(async ({page}) => {
  problems = [];
  page.on("pageerror", (error) => problems.push(String(error)));
  await page.goto("./");
  await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", SOLVED);
  await page.waitForTimeout(100);
});
test.afterEach(() => expect(problems).toEqual([]));

const lines = (page, texts) => page.evaluate((all) => {
  const {sheet} = window;
  const empty = sheet.lines.at(-1);
  let last = empty;
  for (const text of all) last = sheet.insert(last.id, text);
  sheet.remove(empty.id);
}, texts);
const heights = (page, points, curve = 0) => page.evaluate(([at, i]) =>
  at.map((x) => window.graph.curves[i]?.fn?.(x) ?? null), [points, curve]);
const answer = (page, number = 1) => page.locator(".line").nth(number - 1).locator(".answer math-span, .answer math-div, .answer .live");

for (const [keys, at] of Object.entries({
  "y=d/dx(2x)": 2, "d/dx(x^3)": 12, "y=d/dxx^3": 12, "y=d/dx x^3": 12, "y=d/dxsin(x)": Math.cos(2),
  "y=d^2 /dx^2 (x^3)": 12, "y=d^2 /dx^2(x^3)": 12, "y=x+d/dx(x^2)": 6, "y=3d/dx(x^2)": 12,
  "y=d/dx|x|": 1})) {
  test(`typing ${keys}`, async ({page}) => {
    await page.keyboard.type(keys, {delay: 20});
    await expect.poll(async () => (await heights(page, [2]))[0], SOLVED).toBeCloseTo(at, 9);
    await expect(page.locator(".line .message")).toHaveText("");
  });
}

test("other fractions are typed as before", async ({page}) => {
  for (const [keys, latex] of Object.entries({
    "y=1/2x": /\\frac\{1\}\{2x\}/, "y=x/x(x+1)": /\\frac\{x\}\{x\\left\(x\+1\\right\)\}/,
    "y=1/theta": /\\frac\{1\}\{\\theta\}/, "y=1/sin(x)": /\\frac\{1\}\{\\sin/, "d/dtheta": /\\frac\{d\}\{(\\differentialD|d)\s*\\theta\}/, "dy/dx=x": /^\\frac\{dy\}\{dx\}=x$/,
  })) {
    await page.evaluate(() => window.sheet.clear());
    await page.waitForTimeout(80);
    await page.keyboard.type(keys, {delay: 20});
    await expect.poll(() => page.evaluate(() => window.sheet.lines[0].latex)).toMatch(latex);
  }
});

test("the derivative of a function on another line, with a slider", async ({page}) => {
  await lines(page, ["f\\left(x\\right)=a x^2", "y=f'\\left(x\\right)", "a=3", "f'\\left(2\\right)"]);
  await expect.poll(() => heights(page, [1, 2], 1), SOLVED).toEqual([6, 12]);
  await expect(answer(page, 2)).toHaveCount(1);
  await expect(answer(page, 4)).toHaveCount(2);
  await page.evaluate(() => {
    const {sheet} = window;
    sheet.drag(sheet.lines[2].id, "a=5");
    sheet.drop();
  });
  await expect.poll(() => heights(page, [1, 2], 1), SOLVED).toEqual([10, 20]);
});

test("moving a slider moves the derivative at once", async ({page}) => {
  await lines(page, ["y=\\frac{d}{dx}\\left(a x^2\\right)", "a=1"]);
  await expect.poll(() => heights(page, [1]), SOLVED).toEqual([2]);
  const slider = page.locator('.line input[type="range"]').last();
  await slider.focus();
  await page.keyboard.down("ArrowRight");
  await expect.poll(async () => (await heights(page, [1]))[0]).toBeGreaterThan(2);
  await page.keyboard.up("ArrowRight");
  await expect(page.locator(".line .message").first()).toHaveText("");
});

test("the second derivative, typed and as LaTeX", async ({page}) => {
  await lines(page, ["f\\left(x\\right)=x^4", "y=f''\\left(x\\right)", "y=f'''\\left(x\\right)"]);
  await expect.poll(() => heights(page, [2], 1), SOLVED).toEqual([48]);
  await expect.poll(() => heights(page, [2], 2), SOLVED).toEqual([48]);
  await page.evaluate(() => window.sheet.add());
  await page.keyboard.type("y=f''(3)", {delay: 20});
  await expect.poll(() => heights(page, [0], 3), SOLVED).toEqual([108]);
});

test("an integral of a derivative is solved", async ({page}) => {
  await lines(page, ["f\\left(x\\right)=x^3", "\\int_0^2f'\\left(x\\right)\\,dx"]);
  await expect.poll(() => page.evaluate(() =>
    window.solver.state(window.sheet.lines[1].id)?.result?.model?.exact?.latex), SOLVED).toBe("8");
});

test("the special points of a derivative are exact", async ({page}) => {
  await lines(page, ["y=\\frac{d}{dx}\\left(x^3-6x\\right)"]);
  await expect.poll(() => heights(page, [0]), SOLVED).toEqual([-6]);
  const found = await page.evaluate(() => window.solver.exactPoints(
    window.graph.curves[0].sides, [], [[Math.SQRT2, 0]]));
  expect(found[0][0][0]).toBe("√2");
});

test("the example and the key", async ({page}) => {
  await page.locator("#open-examples").click();
  await page.locator("#examples button", {hasText: "a function and its derivative"}).click();
  await expect.poll(() => heights(page, [2], 1), SOLVED).toEqual([9]);
});

test("the selected line says what is wrong right after opening", async ({page}) => {
  await lines(page, ["y=b x"]);
  const message = page.locator(".line .message");
  await expect(message).toContainText("b has no value yet", SOLVED);
  await page.waitForTimeout(600);
  await page.reload();
  await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", SOLVED);
  await expect(message).toContainText("b has no value yet", SOLVED);
});
