// The sheet and the view after closing the page, and the New button.
const {expect, test} = require("@playwright/test");
const SLOW = require("./slow.js");

let problems;

test.beforeEach(async ({page}) => {
  problems = [];
  page.on("pageerror", (error) => problems.push(String(error)));
  await open(page);
});
test.afterEach(() => expect(problems).toEqual([]));

async function open(page) {
  await page.goto("./");
  await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", {timeout: 15_000 * SLOW});
  await page.waitForTimeout(100);
}

const sheet = (page) => page.evaluate(() => JSON.parse(JSON.stringify(window.sheet)));
const view = (page) => page.evaluate(() => ({...window.graph.view}));

async function type(page, ...lines) {
  for (const [i, line] of lines.entries()) {
    if (i) await page.keyboard.press("Enter");
    await page.keyboard.type(line);
  }
}

test("everything is back after closing and opening the page", async ({page, context}) => {
  // Python starts twice here, beside three other pages.
  test.setTimeout(50_000 * SLOW);
  await type(page, "a=2", "y=a sin(x)/x", "x^2+y^2=a^2", "int");
  for (const text of ["0", "a", "sqrt(x)"]) {
    await page.keyboard.type(text);
    await page.keyboard.press("Tab");
  }
  await page.getByLabel("Highest value of a").fill("4");
  await page.keyboard.press("Enter");
  await page.getByRole("button", {name: "Hide the graph of line 2"}).click();
  await page.locator("#graph canvas").hover();
  await page.mouse.wheel(0, 300);
  await expect(page.locator(".answer math-span").first()).toBeVisible({timeout: 15_000 * SLOW});
  const before = [await sheet(page), await view(page)];
  const curves = await page.evaluate(() => window.graph.curves.map(({key, color}) => [key, color]));
  await page.close({runBeforeUnload: true});

  const again = await context.newPage();
  again.on("pageerror", (error) => problems.push(String(error)));
  await open(again);
  expect([await sheet(again), await view(again)]).toEqual(before);
  await expect(again.getByLabel("Highest value of a")).toHaveValue("4");
  await expect.poll(() => again.evaluate(() =>
    window.graph.curves.map(({key, color}) => [key, color]))).toEqual(curves);
  // The integral is solved again, and typing goes on where it was.
  await expect.poll(() => again.evaluate(() =>
    window.solver.state(window.sheet.lines[3].id)?.status), {timeout: 15_000 * SLOW}).toBe("done");
  await again.locator("math-field").first().click();
  await again.keyboard.press("End");
  await again.keyboard.type("5");
  await expect.poll(async () => (await sheet(again)).lines[0].latex).toBe("a=25");
});

test("the last key before leaving is kept", async ({page}) => {
  await type(page, "y=x^2+1");
  await expect.poll(async () => (await sheet(page)).lines[0].latex).toBe("y=x^2+1");
  await page.reload();
  await expect(page.locator("body")).toHaveAttribute("data-ready", "true");
  expect((await sheet(page)).lines[0].latex).toBe("y=x^2+1");
});

test("an old tab that is only closed does not replace newer lines", async ({page, context}) => {
  await type(page, "x");
  await page.waitForTimeout(600);
  const newer = await context.newPage();
  await open(newer);
  await newer.keyboard.press("End");
  await newer.keyboard.type("+7");
  await newer.waitForTimeout(600);
  await page.bringToFront();
  await page.close({runBeforeUnload: true});
  await newer.reload();
  expect((await sheet(newer)).lines[0].latex).toBe("x+7");
});

test("damaged data does not stop the page", async ({page}) => {
  await page.evaluate(() => {
    localStorage.setItem("integral-studio:canvas", '{"version":1,"sheet":{"lines":[{"latex":"\\\\frac{"},3]},"view":{"x":"a"}}');
  });
  await page.reload();
  await expect(page.locator("body")).toHaveAttribute("data-ready", "true");
  expect(await view(page)).toEqual({x: 0, y: 0, scale: 45, stretch: 1});
  await page.getByRole("button", {name: "Add a line"}).click();
  await page.keyboard.type("x");
  await expect.poll(async () => (await sheet(page)).lines.at(-1).latex).toBe("x");
});

test("when saving fails, the page says so", async ({page}) => {
  await page.evaluate(() => {
    Storage.prototype.setItem = () => { throw new DOMException("full", "QuotaExceededError"); };
  });
  await type(page, "x");
  await expect(page.locator("#tip")).toContainText("cannot be saved");
});

test("New asks first, and starts an empty sheet", async ({page}) => {
  await type(page, "a=2", "y=a x");
  await page.getByRole("button", {name: "Zoom in"}).click();
  await expect.poll(() => page.evaluate(() => window.graph.curves.length)).toBe(1);
  await page.getByRole("button", {name: "Clear", exact: true}).click();
  await page.getByRole("button", {name: "Cancel"}).click();
  expect((await sheet(page)).lines).toHaveLength(2);
  await page.getByRole("button", {name: "Clear", exact: true}).click();
  await page.keyboard.press("Escape");
  expect((await sheet(page)).lines).toHaveLength(2);
  await page.getByRole("button", {name: "Clear", exact: true}).click();
  await page.getByRole("button", {name: "Clear sheet"}).click();
  await expect(page.locator(".line")).toHaveCount(1);
  expect(await page.evaluate(() => window.graph.curves.length)).toBe(0);
  expect(await view(page)).toEqual({x: 0, y: 0, scale: 45, stretch: 1});
  // The caret is in the empty line.
  await page.keyboard.type("x^2");
  await expect.poll(async () => (await sheet(page)).lines[0].latex).toBe("x^2");
  await expect.poll(() => page.evaluate(() => window.graph.curves.length)).toBe(1);
});
