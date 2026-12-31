// Undo and Redo, from the buttons and the keyboard, and copying an answer.
const {expect, test} = require("@playwright/test");
const SLOW = require("./slow.js");

const SOLVED = {timeout: 15_000 * SLOW};
const texts = (page) => page.evaluate(() => window.sheet.lines.map(({latex}) => latex));
const shown = (page) => page.locator("#lines math-field").evaluateAll((fields) =>
  fields.map((field) => field.value));
const PAUSE = 700;

test.beforeEach(async ({page}) => {
  await page.goto("./");
  await expect(page.locator("body")).toHaveAttribute("data-ready", "true");
  await page.waitForTimeout(100);
});

// The cross appears when the pointer is on the line.
async function removeFirst(page) {
  await page.locator(".line").first().hover();
  await page.getByRole("button", {name: "Remove line 1"}).click();
}

async function both(page, wanted) {
  await expect.poll(() => texts(page)).toEqual(wanted);
  await expect.poll(() => shown(page)).toEqual(wanted);
}

test("⌘Z brings a removed line back and leaves the others alone", async ({page}) => {
  const integral = "\\int_0^{2\\pi}\\sin\\left(x\\right)e^{x}\\,dx";
  await page.keyboard.type("y=x");
  await page.keyboard.press("Enter");
  await page.keyboard.type("int0");
  await page.keyboard.press("Tab");
  await page.keyboard.type("2pi");
  await page.keyboard.press("Tab");
  await page.keyboard.type("sin(x)e^x");
  await both(page, ["y=x", integral]);
  await removeFirst(page);
  await both(page, [integral]);
  await page.keyboard.press("Meta+z");
  await both(page, ["y=x", integral]);
  await page.keyboard.press("Meta+Shift+z");
  await both(page, [integral]);
  await page.keyboard.press("Control+z");
  await both(page, ["y=x", integral]);
});

test("typing is taken back in pieces, with the caret where it was", async ({page}) => {
  await page.keyboard.type("y=x+1");
  await page.waitForTimeout(PAUSE);
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.type("5");
  await both(page, ["y=x5+1"]);
  await page.keyboard.press("Meta+z");
  await both(page, ["y=x+1"]);
  await page.keyboard.type("7");
  await both(page, ["y=x7+1"]);
  await expect(page.locator("#redo")).toBeDisabled();
  await page.locator("#undo").click();
  await page.locator("#undo").click();
  await both(page, [""]);
  await expect(page.locator("#undo")).toBeDisabled();
  await page.locator("#redo").click();
  await both(page, ["y=x+1"]);
  await page.keyboard.type("2");
  await both(page, ["y=x+12"]);
});

test("moving about after an undo keeps what can be made again", async ({page}) => {
  await page.keyboard.type("y=1/2");
  await page.keyboard.press("Enter");
  await page.keyboard.type("y=sqrt");
  await page.keyboard.type("x");
  await page.waitForTimeout(PAUSE);
  const before = await texts(page);
  await removeFirst(page);
  await page.keyboard.press("Meta+z");
  for (const key of ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"]) await page.keyboard.press(key);
  await both(page, before);
  await expect(page.locator("#redo")).toBeEnabled();
});

test("a new sheet and an example can both be taken back", async ({page}) => {
  await page.keyboard.type("y=x");
  await page.keyboard.press("Enter");
  await page.keyboard.type("y=2");
  await page.getByRole("button", {name: "Clear", exact: true}).click();
  await page.getByRole("button", {name: "Clear sheet"}).click();
  await both(page, [""]);
  await page.keyboard.press("Meta+z");
  await both(page, ["y=x", "y=2"]);
  await expect.poll(() => page.evaluate(() => window.graph.curves.length), SOLVED).toBe(2);
  await page.locator("#open-examples").click();
  await page.locator("#examples .rows button").nth(3).click();
  await expect.poll(async () => (await texts(page)).length).toBe(4);
  await page.keyboard.press("Meta+z");
  await both(page, ["y=x", "y=2"]);
});

test("the end of a slider keeps its own undo", async ({page}) => {
  await page.keyboard.type("a=2");
  const end = page.getByLabel("Highest value of a");
  await end.click();
  await page.keyboard.press("Meta+z");
  await both(page, ["a=2"]);
});

test("the answer can be copied as text, LaTeX and a number", async ({page, context, browserName}) => {
  if (browserName === "chromium") await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.evaluate(() => {
    window.copied = [];
    navigator.clipboard.writeText = async (text) => { window.copied.push(text); };
  });
  await page.keyboard.type("int0");
  await page.keyboard.press("Tab");
  await page.keyboard.type("1");
  await page.keyboard.press("Tab");
  await page.keyboard.type("x^2");
  const copy = page.getByRole("group", {name: "Copy"});
  await expect(copy.getByRole("button")).toHaveText(["Answer", "LaTeX", "Number"], SOLVED);
  for (const button of await copy.getByRole("button").all()) await button.click();
  expect(await page.evaluate(() => window.copied)).toEqual(["1/3", "\\frac{1}{3}", "0.333333333333"]);
  await expect(page.locator("#tip")).toHaveText("Copied: 0.333333333333");
});
