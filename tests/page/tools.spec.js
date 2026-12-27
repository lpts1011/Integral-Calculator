// The graph's tools, the animation and the windows.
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
  for (const text of parts) {
    if (text) await page.keyboard.type(text);
    await page.keyboard.press("Tab");
  }
}

const lines = (page) => page.evaluate(() => window.sheet.lines.map(({latex}) => latex));
const view = (page) => page.evaluate(() => ({...window.graph.view}));
const box = (page) => page.locator("#graph canvas").boundingBox();

test("Fit shows the whole integral, and the arrows go through the views", async ({page}) => {
  await integral(page, "0", "6", "e^x");
  await expect(page.locator("#animate")).toBeEnabled(SOLVED);
  await page.waitForTimeout(400);
  await page.locator("#fit").click();
  const corners = await page.evaluate(() => [
    window.graph.toGraph(0, window.graph.height), window.graph.toGraph(window.graph.width, 0)]);
  expect(corners[0].x).toBeLessThan(0);
  expect(corners[1].x).toBeGreaterThan(6);
  expect(corners[1].y).toBeGreaterThan(Math.exp(6));
  await page.locator("#back").click();
  expect(await view(page)).toEqual({x: 0, y: 0, scale: 45, stretch: 1});
  await page.locator("#forward").click();
  expect((await view(page)).stretch).toBeLessThan(0.1);
});

test("circles, clicks and marks are right when the axes differ", async ({page}) => {
  await page.keyboard.type("x^2+y^2=400");
  await expect.poll(() => page.evaluate(() => window.graph.curves.length)).toBe(1);
  await page.evaluate(() => window.graph.showRange(-30, 30, -100, 100));
  await page.waitForTimeout(200);
  const {x, y} = await box(page);
  const at = await page.evaluate(() => window.graph.toScreen(20 * Math.cos(1), 20 * Math.sin(1)));
  await page.mouse.click(x + at.x, y + at.y);
  await expect.poll(() => page.evaluate(() => window.graph.marks.map(({text}) => text).sort()))
    .toEqual(["(0, 20)", "(0, −20)", "(20, 0)", "(−20, 0)"]);
});

test("a rectangle zooms, and dragging moves again afterwards", async ({page}) => {
  const {x, y, width, height} = await box(page);
  await page.locator("#box").click();
  await page.mouse.move(x + width / 2, y + height / 2);
  await page.mouse.down();
  await page.mouse.move(x + width / 2 + 90, y + height / 2 - 45, {steps: 4});
  await page.mouse.up();
  await expect.poll(async () => (await view(page)).x).toBeCloseTo(1, 1);
  expect((await view(page)).y).toBeCloseTo(0.5, 1);
  await expect(page.locator("#box")).toHaveAttribute("aria-pressed", "false");
});

test("the animation adds up the area, ends with the value and follows the pointer", async ({page}) => {
  await integral(page, "0", "2", "x");
  await expect(page.locator("#animate")).toBeEnabled(SOLVED);
  await page.locator("#speed").fill("17");
  await expect(page.locator("#speed-text")).toHaveText("10×");
  const sweep = () => page.evaluate(() => window.graph.sweep);
  await page.locator("#animate").click();
  await expect.poll(async () => (await sweep())?.title).toMatch(/^Area so far: \+/);
  await expect.poll(async () => (await sweep())?.title).toBe("Total: 2");
  await expect(page.locator("#animate")).toHaveText("↻ Replay");
  const {x, y} = await box(page);
  const at = await page.evaluate(() => window.graph.toScreen(1, 0));
  await page.mouse.move(x + at.x, y + 60);
  await expect.poll(async () => Number((await sweep()).title.split("+")[1])).toBeCloseTo(0.5, 1);
  // Any change ends it.
  await page.locator("#lines math-field").click();
  await page.keyboard.press("Enter");
  await expect.poll(sweep).toBeNull();
  await expect(page.locator("#animate")).toBeDisabled();
});

test("Save gives a picture", async ({page}) => {
  const [download] = await Promise.all([
    page.waitForEvent("download"), page.locator("#save-graph").click()]);
  expect(download.suggestedFilename()).toBe("IntegralCanvas graph.png");
});

test("examples and history put integrals on the sheet", async ({page}) => {
  await page.locator("#open-examples").click();
  await page.locator("#examples .rows button").nth(3).click();
  await expect.poll(() => lines(page)).toEqual(["a=2", "\\int_0^1a\\cdot x\\,dx"]);
  await page.locator("#examples .titlebar button").click();
  await expect(page.locator("#examples")).toBeHidden();
  await expect(page.locator(".answer").nth(1)).toContainText("FriCAS agrees", SOLVED);
  await page.getByRole("button", {name: "New", exact: true}).click();
  await page.getByRole("button", {name: "New sheet"}).click();
  await page.locator("#open-history").click();
  await expect(page.locator("#history .rows button")).toHaveCount(1);
  await page.locator("#history .rows button").click();
  // The value of a is written out, for the line with a is gone.
  await expect(page.locator(".answer").first()).toContainText("FriCAS agrees", SOLVED);
  expect((await lines(page)).join()).not.toContain("a");
  await page.locator("#search-history").fill("impossible");
  await expect(page.locator("#history .rows button")).toHaveCount(0);
  await page.locator("#search-history").fill("");
  await page.locator("#clear-history").click();
  await expect(page.locator("#history .rows button")).toHaveCount(0);
  await page.locator("#undo-clear").click();
  await expect(page.locator("#history .rows button")).toHaveCount(1);
});

test("the math keyboard types at the caret", async ({page}) => {
  await page.locator("#open-keyboard").click();
  const key = (name) => page.locator("#keyboard .keys").getByText(name, {exact: true}).click();
  await key("√x");
  await page.keyboard.type("x");
  await key("→");
  await page.keyboard.type("+");
  await page.locator("#keyboard .tabs").getByText("Symbols").click();
  await key("π");
  await expect.poll(() => lines(page)).toEqual(["\\sqrt{x}+\\pi"]);
  const before = await page.locator("#keyboard").boundingBox();
  await page.mouse.move(before.x + 200, before.y + 14);
  await page.mouse.down();
  await page.mouse.move(before.x + 260, before.y + 54, {steps: 3});
  await page.mouse.up();
  const after = await page.locator("#keyboard").boundingBox();
  expect([after.x - before.x, after.y - before.y]).toEqual([60, 40]);
});

test("graph focus keeps the column widths and Escape brings them back", async ({page}) => {
  const graph = page.locator("#graph");
  const before = await graph.boundingBox();
  await page.locator("#focus-graph").click();
  expect((await graph.boundingBox()).width).toBeGreaterThan(before.width);
  await page.keyboard.press("Escape");
  expect((await graph.boundingBox()).width).toEqual(before.width);
});

test("a transfer immediately after Undo uses the restored parameter names", async ({page}) => {
  await page.evaluate(() => {
    const last = sheet.insert(sheet.lines[0].id, "a=2");
    sheet.select(last.id);
    sheet.clear();
    sheet.undo();
    window.openIntegral({function: "a*x", filled: "5*x", lower: "0", upper: "a",
      resolvedLimits: ["0", "5"], variable: "x", values: {a: "5"}});
  });
  await expect.poll(() => page.evaluate(() => window.chosenIntegral())).toMatchObject({
    function: "5*x", lower: "0", upper: "5"});
  expect((await lines(page)).filter((line) => line.startsWith("a="))).toEqual(["a=2"]);
});
