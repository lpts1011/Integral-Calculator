// The slope field of dy/dx = ..., and the switches for a function and its antiderivative.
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

const texts = (page) => page.evaluate(() => window.sheet.lines.map(({latex}) => latex));
const drawn = (page) => page.evaluate(() =>
  window.graph.curves.map(({slopes, dashed}) => (slopes ? "slopes" : dashed ? "F" : "f")));
// The share of coloured pixels in a rectangle of the graph.
const ink = (page, from, to, low, high) => page.evaluate(([a, b, c, d]) => {
  const {graph} = window;
  graph.draw();
  const [first, last] = [graph.toScreen(a, d), graph.toScreen(b, c)];
  const [w, h] = [last.x - first.x, last.y - first.y].map((size) => Math.round(size * graph.ratio));
  const {data} = graph.canvas.getContext("2d").getImageData(
    Math.round(first.x * graph.ratio), Math.round(first.y * graph.ratio), w, h);
  let count = 0;
  for (let i = 0; i < data.length; i += 4) if (data[i + 2] > data[i] + 60) count += 1;
  return count / (w * h);
}, [from, to, low, high]);

for (const [name, keys] of Object.entries({
  "dy/dx = without the arrow key": "dy/dx=x-y", "dy/dx ==": "dy/dx==x-y", "y'": "y'=x-y"})) {
  test(`a slope field from ${name}`, async ({page}) => {
    await page.keyboard.type(keys, {delay: 15});
    await expect.poll(() => drawn(page), SOLVED).toEqual(["slopes"]);
    const at = (x, y) => page.evaluate(([a, b]) => window.graph.curves[0].slopes(a, b), [x, y]);
    expect(await at(3, 1)).toBe(2);
    expect(await at(1, 3)).toBe(-2);
    await expect(page.locator(".line .message")).toHaveText("");
    await expect(page.locator(".domain input")).toHaveCount(4);
    expect(await ink(page, -4, 4, -4, 4)).toBeGreaterThan(.02);
  });
}

test("the domain and range are kept to, and can be undone", async ({page}) => {
  await page.keyboard.type("dy/dx=x y", {delay: 15});
  await expect.poll(() => drawn(page), SOLVED).toEqual(["slopes"]);
  const box = (name) => page.getByLabel(`${name} of the slope field`);
  for (const [name, text] of [["Lowest x", "-2"], ["Highest x", "pi/2"], ["Lowest y", "0"], ["Highest y", "3"]]) {
    await box(name).fill(text);
    await box(name).press("Enter");
  }
  await expect.poll(() => page.evaluate(() => window.graph.curves[0].domain))
    .toEqual({x: [-2, Math.PI / 2], y: [0, 3]});
  expect(await ink(page, -1.8, 1.4, .2, 2.8)).toBeGreaterThan(.02);
  for (const outside of [[-4, -2.4, -4, 4], [2, 4, -4, 4], [-4, 4, 3.4, 5], [-4, 4, -4, -.4]]) {
    expect(await ink(page, ...outside)).toBe(0);
  }
  // The ends are where the marks end: 2 is a point of the grid, so there is one.
  expect(await ink(page, -2.15, -1.85, .2, 2.8)).toBeGreaterThan(0);
  await page.locator("#fit").click();
  const view = await page.evaluate(() => [window.graph.toGraph(0, 0), window.graph.toGraph(window.graph.width, window.graph.height)]);
  expect(view[0].x).toBeGreaterThan(-2.6);
  expect(view[1].y).toBeGreaterThan(-.5);
  // A mistake is explained; the axis is open meanwhile.
  await box("Lowest y").fill("5");
  await box("Lowest y").press("Enter");
  await expect(page.locator(".domain .problem")).toContainText("must be the smaller one");
  await page.locator("#undo").click();
  await expect(box("Lowest y")).toHaveValue("0");
  await expect(page.locator(".domain .problem")).toHaveText("");
  await page.reload();
  await expect.poll(() => drawn(page), SOLVED).toEqual(["slopes"]);
  await expect(box("Highest x")).toHaveValue("pi/2");
});

test("a slope field follows a slider, and stays beside curves", async ({page}) => {
  await page.keyboard.type("a=2");
  await page.keyboard.press("Enter");
  await page.keyboard.type("y'=a x", {delay: 15});
  await page.keyboard.press("Enter");
  await page.keyboard.type("y=x^2-1");
  await expect.poll(() => drawn(page), SOLVED).toEqual(["slopes", "f"]);
  const slope = () => page.evaluate(() => window.graph.curves[0].slopes(1, 0));
  expect(await slope()).toBe(2);
  await page.evaluate(() => { window.graph.marked = window.graph.curves[1].key; window.graph.redraw(); });
  await expect.poll(() => page.evaluate(() => window.graph.marks.length)).toBe(3);
  await page.getByRole("slider", {name: "Value of a"}).focus();
  await page.keyboard.press("ArrowRight");
  await expect.poll(slope).toBeGreaterThan(2);
  await page.getByRole("button", {name: "Hide the graph of line 2"}).click();
  expect(await drawn(page)).toEqual(["f"]);
});

test("f and its antiderivative F are shown and hidden independently", async ({page}) => {
  await page.keyboard.type("y=x");
  await page.keyboard.press("Enter");
  await page.keyboard.type("int");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.type("cos(x)");
  await expect.poll(() => drawn(page), SOLVED).toEqual(["f", "f", "F"]);
  const f = page.getByRole("button", {name: /the graph of line 2$/});
  const F = page.getByRole("button", {name: /the antiderivative of line 2$/});
  await expect(F).toBeVisible();
  // Only a line with an antiderivative has the second switch.
  await expect(page.getByRole("button", {name: /the antiderivative of line 1$/})).toBeHidden();
  await f.click();
  expect(await drawn(page)).toEqual(["f", "F"]);
  await F.click();
  expect(await drawn(page)).toEqual(["f"]);
  await f.click();
  expect(await drawn(page)).toEqual(["f", "f"]);
  await page.waitForTimeout(500);
  await page.reload();
  await expect(F).toHaveAttribute("aria-label", "Show the antiderivative of line 2", SOLVED);
  await expect.poll(() => drawn(page), SOLVED).toEqual(["f", "f"]);
});
