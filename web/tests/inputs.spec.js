// Parameter rows, the letter after d, and the notice on an outdated result.
const {test, expect} = require("@playwright/test");

const {calculate, exactLatex, fieldValue, fill, snapshot, waitReady} = require("./helpers");

async function type(page, id, text) {
  await page.locator(`#${id}`).evaluate((field) => field.focus());
  await page.waitForTimeout(200);
  await page.keyboard.type(text, {delay: 50});
}

const row = (page, name) => page.locator(`#parameter-rows [data-name="${name}"]`);

test("each letter in the function gets one row with one value", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "1"});
  await type(page, "function", "a*x^2");
  await expect(row(page, "a").locator(".value")).toHaveValue("1");
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");

  // A typed value stays as written, moves the slider and gives the new result.
  await row(page, "a").locator(".value").fill("pi");
  // Leave the exact value uncommitted beyond the 400 ms background refresh.
  await page.waitForTimeout(550);
  await expect(row(page, "a").locator(".value")).toHaveValue("pi");
  await row(page, "a").locator(".value").press("Enter");
  await expect.poll(() => exactLatex(page)).toBe("\\frac{\\pi}{3}");
  expect(Number(await row(page, "a").locator("input[type=range]").inputValue())).toBeCloseTo(3.14, 1);

  // The slider writes into the same box.
  const slider = row(page, "a").locator("input[type=range]");
  await slider.evaluate((element) => {
    element.value = "2";
    element.dispatchEvent(new Event("input", {bubbles: true}));
  });
  await expect(row(page, "a").locator(".value")).toHaveValue("2");
  await slider.evaluate((element) => element.dispatchEvent(new Event("change", {bubbles: true})));
  await expect.poll(() => exactLatex(page)).toBe("\\frac{2}{3}");

  // Not a number: the last good value comes back.
  await row(page, "a").locator(".value").fill("two");
  await row(page, "a").locator(".value").press("Tab");
  await expect(row(page, "a").locator(".value")).toHaveValue("2");

  await fill(page, {lower: "0", upper: "1", func: "x"});
  await expect(row(page, "a")).toHaveCount(0);
  await fill(page, {lower: "0", upper: "1", func: "a*x+b", parameters: "a=2, b=1"});
  await expect(row(page, "b").locator(".value")).toHaveValue("1");
  await page.locator("#reset").click();
  await expect(page.locator("#parameter-rows")).toBeEmpty();
});

test("a function without its brackets is no product of letters", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "1", func: "sinx"});
  await page.waitForTimeout(800);
  await expect(page.locator("#parameter-rows")).toBeEmpty();
  await page.locator("#calculate").click();
  await expect(page.locator("#error")).toContainText("sin(x)");
});

test("a fraction after a function is calculated as it is shown", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "pi"});
  await type(page, "function", "sinx/2");
  const latex = await page.locator("#function").evaluate((field) => field.getValue("latex"));
  expect(latex).toBe("\\sin\\frac{x}{2}");
  await calculate(page);
  expect(await exactLatex(page)).toBe("2");
});

test("calculations saved by an earlier version open as they were calculated", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  const old = (latex) => page.evaluate((value) => window.FieldText.repair(value), latex);
  expect(await old("\\sin\\frac{x}{x}")).toBe("\\frac{\\sin\\left(x\\right)}{x}");
  expect(await old("\\exp\\frac{x}{x}^2")).toBe("\\frac{e^{x}}{x^{2}}");
  expect(await old("\\frac{\\sin\\left(x\\right)}{x}")).toBe("\\frac{\\sin\\left(x\\right)}{x}");
  // As Integral Studio Web 10.x kept it, without the word that it is as shown.
  await page.evaluate(() => {
    localStorage.setItem("integral-studio:history", JSON.stringify([{
      fields: {function: "\\ln\\frac{x}{x}", lower: "1", upper: "e", variable: "x", parameters: ""},
      method: "auto", engine: "auto", delta: "", label: "ln(x)/x", time: 1}]));
  });
  await page.reload();
  await waitReady(page);
  await page.locator("#history").click();
  await page.getByText("ln(x)/x").first().click();
  await expect.poll(() => exactLatex(page), {timeout: 30_000}).toBe("\\frac{1}{2}");
});

test("a function with a name of its own is shown and explained", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "pi", func: "sin(x)/x"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\operatorname{Si}{\\left(\\pi \\right)}");
  await expect(page.frameLocator("#summary").locator("#exact")).toContainText("Si(x) is the sine integral");
});

test("the letter after d can be changed", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  expect(await fieldValue(page, "variable")).toBe("x");
  await type(page, "variable", "t");
  expect(await fieldValue(page, "variable")).toBe("t");
  await fill(page, {lower: "0", upper: "1", func: "x*t^2", parameters: "x=3"});
  await expect(row(page, "x").locator(".value")).toHaveValue("3");
  await calculate(page);
  expect(await exactLatex(page)).toBe("1");
  const graph = decodeURIComponent(await page.locator("#graph").getAttribute("src"));
  expect(graph).toContain("f(t)");
  expect(graph).not.toContain("f(x)");

  await fill(page, {func: "x*t^2", parameters: "x=3"});
  await calculate(page);
  expect(await exactLatex(page)).toContain("t^{3}");
  const steps = JSON.stringify((await snapshot(page, "steps")).model.methods);
  expect(steps).toMatch(/dt/);
  expect(steps).not.toMatch(/dx/);

  // An empty box means x, and Reset brings x back.
  await page.locator("#variable").evaluate((field) => field.focus());
  await page.waitForTimeout(200);
  await page.keyboard.press("Backspace");
  await page.locator("#function").evaluate((field) => field.focus());
  await expect.poll(() => fieldValue(page, "variable")).toBe("x");
  await type(page, "variable", "theta");
  await expect.poll(() => fieldValue(page, "variable")).toBe("theta");
  await page.locator("#reset").click();
  expect(await fieldValue(page, "variable")).toBe("x");

  // e is a constant.
  await type(page, "variable", "e");
  await fill(page, {lower: "0", upper: "1", func: "x"});
  await page.locator("#calculate").click();
  await expect(page.locator("#error")).toContainText("one letter after d");
});

test("a result says when the inputs have changed", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  const note = page.frameLocator("#summary").locator("#stale-note");
  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await expect(note).toBeHidden();
  await calculate(page);
  await expect(note).toBeHidden();
  await fill(page, {lower: "0", upper: "2", func: "x^2"});
  await expect(note).toBeVisible();
  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await expect(note).toBeHidden();
  await fill(page, {lower: "0", upper: "2", func: "x^2"});
  await calculate(page);
  await expect(note).toBeHidden();
  expect(await exactLatex(page)).toBe("\\frac{8}{3}");
});

test("another way to solve makes the result old, and a comparison keeps it", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  const note = page.frameLocator("#summary").locator("#stale-note");
  await fill(page, {lower: "0", upper: "3", func: "sin(x)"});
  await calculate(page);
  await page.locator("#more-options").click();
  const graph = await page.locator("#graph").getAttribute("src");
  await page.locator("#compare").click();
  await expect(page.locator("#comparison tr")).toHaveCount(5, {timeout: 60_000});
  await waitReady(page);
  expect(await exactLatex(page)).toContain("cos");
  expect(await page.locator("#graph").getAttribute("src") === graph).toBe(true);
  await page.selectOption("#method", "Simpson");
  await expect(note).toBeVisible();
  await page.selectOption("#method", "Auto");
  await expect(note).toBeHidden();
  await page.selectOption("#engine", "rubi");
  await expect(note).toBeVisible();
});

test("the method goes along to Canvas and back", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "3", func: "sin(x)"});
  await page.locator("#more-options").click();
  await page.selectOption("#method", "Simpson");
  await page.locator("#transfer").click();
  const canvas = page.frameLocator("#canvas-view");
  await expect(canvas.locator("[data-part=method]")).toHaveValue("Simpson", {timeout: 60_000});
  await expect(canvas.locator("[data-part=engines]")).toBeHidden();
  await canvas.locator("[data-part=method]").selectOption("Romberg");
  await expect(canvas.locator(".answer")).toContainText("Method: Romberg", {timeout: 60_000});
  await page.locator("#transfer").click();
  await expect(page.locator("#method")).toHaveValue("Romberg");
});

test("the table shows only rows that say something of their own", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  const rows = page.frameLocator("#summary");
  for (const [upper, func, exact, result] of [
    ["3", "x^2", true, false], ["1", "x^3", true, true], ["1", "1/x", false, true], ["", "x^2", true, false],
  ]) {
    await fill(page, {lower: upper && "0", upper, func});
    await calculate(page);
    await expect(rows.locator("#exact")).toBeVisible({visible: exact});
    await expect(rows.locator("#result")).toBeVisible({visible: result});
  }
});

test.describe("narrow window", () => {
  test.use({viewport: {width: 640, height: 812}});

  test("the rows and the letter fit", async ({page}) => {
    await page.goto("./");
    await waitReady(page);
    await fill(page, {lower: "0", upper: "1", func: "a*x+b"});
    await expect(row(page, "b")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(640);
    for (const box of [row(page, "a").locator("input[type=range]"), page.locator("#variable")]) {
      const {x, width} = await box.boundingBox();
      expect(width).toBeGreaterThan(30);
      expect(x + width).toBeLessThanOrEqual(640);
    }
  });
});

test("the steps show a course method, limits and why an integral diverges", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  const run = async (func, lower, upper) => {
    await fill(page, {func, lower, upper});
    await calculate(page);
    return (await snapshot(page, "steps")).model.methods[0];
  };
  const steps = page.frameLocator("#steps");

  const conjugate = await run("1/(1+sin(x))", "", "");
  expect(conjugate.steps.map((step) => step.key)).toContain("step_conjugate");
  await expect(steps.getByText("Multiply by the conjugate")).toBeVisible();

  const pieces = await run("1/(5+4*cos(x))", "0", "2*pi");
  expect(pieces.steps.map((step) => step.key)).toContain("step_split_jump");
  await expect(steps.getByText("Split where the antiderivative jumps")).toBeVisible();

  const divergent = await run("1/x", "1", "inf");
  expect(divergent.label).toBe("Why it diverges");
  await expect(steps.getByText("There is no finite limit")).toBeVisible();
  expect((await snapshot(page, "summary")).model.result.text_key).toBe("divergent");
});
