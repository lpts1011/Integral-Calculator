// Typed formulas and the curves they give, with the real engine.
const {expect, test} = require("@playwright/test");
const SLOW = require("./slow.js");

let problems;

test.beforeEach(async ({page}) => {
  problems = [];
  page.on("pageerror", (error) => problems.push(String(error)));
});
test.afterEach(() => expect(problems).toEqual([]));

async function open(page) {
  await page.goto("./");
  await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", {timeout: 15_000 * SLOW});
  await page.waitForTimeout(100);
}

async function type(page, ...lines) {
  for (const [i, line] of lines.entries()) {
    if (i) await page.keyboard.press("Enter");
    await page.keyboard.type(line);
  }
}

const NONE = "none";
// The values at x of each curve that is drawn.
const values = (page, x) => page.evaluate(([at, none]) =>
  window.graph.curves.map(({fn}) => {
    const y = fn(at);
    return Number.isFinite(y) ? Number(y.toFixed(6)) : none;
  }), [x, NONE]);
const message = (page, line) => page.locator(".line").nth(line - 1).locator(".message");
const answer = (page, line) => page.locator(".line").nth(line - 1).locator(".answer math-span");

// Whether a pixel near the point (x, y) of the graph has a line's colour.
const inked = (page, x, y, room = 2) => page.evaluate(([gx, gy, r]) => {
  const {canvas, ratio} = window.graph;
  const at = window.graph.toScreen(gx, gy);
  const size = Math.round((2 * r + 1) * ratio);
  const {data} = canvas.getContext("2d").getImageData(
    Math.round((at.x - r) * ratio), Math.round((at.y - r) * ratio), size, size);
  // Navy: the first line's colour. The grid is grey.
  for (let i = 0; i < data.length; i += 4) {
    if (data[i] < 60 && data[i + 1] < 60 && data[i + 2] > 100) return true;
  }
  return false;
}, [x, y, room]);

test("curves, named functions and values work together", async ({page}) => {
  await open(page);
  await type(page, "y=a f(x)", "f(x)=x^2+1", "a=2", "f(3)");
  await expect.poll(() => values(page, 2)).toEqual([10, 5]);
  await expect(answer(page, 4)).toHaveAttribute("aria-label", /equals 10$/);
  await expect(answer(page, 3)).toHaveCount(0);
  // A changed value reaches the curve that uses it.
  await page.locator("math-field").nth(2).click();
  await page.keyboard.press("End");
  await page.keyboard.press("Backspace");
  await page.keyboard.type("3");
  await expect.poll(() => values(page, 2)).toEqual([15, 5]);
});

test("formulas are read as typed", async ({page}) => {
  await open(page);
  const cases = {
    "x^10": 2 ** 10,
    "x^12+1": 2 ** 12 + 1,
    "log(x)": Math.log(2),
    "ln(x)": Math.log(2),
    "sin(x)^2/2": Math.sin(2) ** 2 / 2,
    "atan(x)": Math.atan(2),
    "floor(x/3)": 0,
    "sqrt(x)": Math.SQRT2,
    "1/x": 0.5,
    "abs(x-5)": 3,
    "e^x": Math.exp(2),
    "xsin(x)": 2 * Math.sin(2),
    "2pix": 4 * Math.PI,
    "erf(x)": 0.995322,
  };
  await page.evaluate((count) => {
    for (let i = 1; i < count; i += 1) window.sheet.add();
  }, Object.keys(cases).length);
  for (const [i, text] of Object.keys(cases).entries()) {
    await page.locator("math-field").nth(i).click();
    await page.keyboard.type(text);
  }
  await expect.poll(() => values(page, 2)).toEqual(
    Object.values(cases).map((value) => Number(value.toFixed(6))));
});

test("a power after a fraction is the power of the whole fraction", async ({page}) => {
  await open(page);
  await page.keyboard.type("y=x/2");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.type("^2");
  await expect.poll(() => page.evaluate(() => window.sheet.lines[0].latex)).toBe("y=\\frac{x}{2}^2");
  await expect.poll(() => values(page, 4)).toEqual([4]);
});

test("tan x, 1/x and floor(x) have no false vertical lines", async ({page}) => {
  await open(page);
  for (const [text, on, off] of [
    ["tan(x)", [[Math.PI / 4, 1], [-Math.PI / 4, -1], [Math.atan(3), 3]], [[Math.PI / 2, 0], [Math.PI / 2, 1]]],
    ["1/x", [[1, 1], [-1, -1], [0.3, 1 / 0.3]], [[0.06, 1], [-0.06, -1]]],
    ["floor(x)", [[0.5, 0], [1.5, 1], [-0.5, -1]], [[1, 0.5], [2, 1.5], [-1, -1.5]]],
  ]) {
    await page.evaluate(() => window.sheet.remove(window.sheet.selected));
    await page.locator("math-field").first().click();
    await page.keyboard.type(text);
    await expect.poll(() => inked(page, ...on[0])).toBe(true);
    for (const point of on) expect(await inked(page, ...point), `${text} at ${point}`).toBe(true);
    for (const point of off) expect(await inked(page, ...point), `${text} at ${point}`).toBe(false);
  }
});

test("hiding, removing and undoing change the curves", async ({page}) => {
  await open(page);
  await type(page, "x", "x+1");
  await expect.poll(() => values(page, 0)).toEqual([0, 1]);
  await page.getByRole("button", {name: "Hide the graph of line 1"}).click();
  expect(await values(page, 0)).toEqual([1]);
  await page.getByRole("button", {name: "Remove line 2"}).click();
  await expect.poll(() => values(page, 0)).toEqual([]);
  await page.getByRole("button", {name: "Undo"}).click();
  await expect.poll(() => values(page, 0)).toEqual([1]);
});

test("a message waits for the typing to stop, and goes when the line is right", async ({page}) => {
  await open(page);
  await page.keyboard.type("y=b x");
  await page.waitForTimeout(300);
  await expect(message(page, 1)).toBeEmpty();
  await expect(message(page, 1)).toHaveText(
    "b has no value yet. Add a line such as b = 2.Add a slider");
  await page.keyboard.press("Enter");
  await page.keyboard.type("b=2");
  await expect(message(page, 1)).toBeEmpty();
  await expect.poll(() => values(page, 3)).toEqual([6]);
  // A half-typed line has neither a curve nor a message.
  await page.keyboard.press("Enter");
  await page.keyboard.type("x+");
  await page.waitForTimeout(1000);
  await expect(message(page, 3)).toBeEmpty();
  expect(await values(page, 3)).toEqual([6]);
});

test("one bad line leaves the others alone", async ({page}) => {
  await open(page);
  await type(page, "x^2", "foo(x)", "x<2", "x+3");
  await expect.poll(() => values(page, 2)).toEqual([4, 5]);
  await expect(message(page, 3)).toHaveText("Inequalities cannot be drawn yet.");
});

test("five curves move within the time of a frame", async ({page}) => {
  test.skip(SLOW > 1, "measures the computer");
  await open(page);
  await type(page, "tan(x)", "x sin(x)", "floor(x)", "e^(-x^2)", "sin(1/x)");
  await expect.poll(async () => (await values(page, 1)).length).toBe(5);
  const slowest = await page.evaluate(() => {
    const times = [];
    for (let i = 0; i < 60; i += 1) {
      window.graph.view.x += 0.05;
      window.graph.view.scale *= 1.01;
      const start = performance.now();
      window.graph.draw();
      times.push(performance.now() - start);
    }
    return times.sort((a, b) => a - b)[54];
  });
  console.log(`      nine frames in ten took at most ${slowest.toFixed(1)} ms`);
  expect(slowest).toBeLessThan(16);
});

test("typing works while the engine loads, and a failed load says so", async ({page}) => {
  await page.route("**/engine.zip", (route) => route.abort());
  await page.goto("./");
  await expect(page.locator("body")).toHaveAttribute("data-ready", "true");
  await page.keyboard.type("y=x");
  await expect(page.locator("#status")).toContainText("could not load", {timeout: 15_000 * SLOW});
  await expect.poll(() => page.evaluate(() => window.sheet.lines[0].latex)).toBe("y=x");
});
