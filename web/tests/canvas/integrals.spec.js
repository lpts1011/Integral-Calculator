// Integrals from the keyboard to the answer, with the real engine.
const {expect, test} = require("@playwright/test");
const SLOW = require("./slow.js");

let problems;

test.beforeEach(async ({page}) => {
  problems = [];
  page.on("pageerror", (error) => problems.push(String(error)));
  await page.goto("./");
  await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", {timeout: 15_000 * SLOW});
  await page.waitForTimeout(100);
});
test.afterEach(() => expect(problems).toEqual([]));

const SOLVED = {timeout: 15_000 * SLOW};
const line = (page, number) => page.locator(".line").nth(number - 1);
// The answer as LaTeX and text, from the solver itself.
const state = (page, number) => page.evaluate((index) => {
  const found = window.solver.state(window.sheet.lines[index].id);
  const model = found?.result?.model;
  return found && {
    status: found.status, error: found.error, exact: model?.exact, number: model?.result,
    methods: found.methods?.map((method) => method.label), primitive: found.result?.antiderivative,
  };
}, number - 1);
const solved = (page, number = 1) =>
  expect.poll(async () => (await state(page, number))?.status, SOLVED).toBe("done");
const areas = (page) => page.evaluate(() => window.graph.curves.map((curve) => curve.area ?? null));

async function integral(page, lower, upper, body, variable = "") {
  await page.keyboard.type("int");
  for (const text of [lower, upper, body]) {
    if (text) await page.keyboard.type(text);
    await page.keyboard.press("Tab");
  }
  if (variable) await page.keyboard.type(variable);
}

test("a definite integral: answer, steps and shaded area", async ({page}) => {
  await integral(page, "0", "1", "x^2");
  await solved(page);
  expect((await state(page, 1)).exact.latex).toBe("\\frac{1}{3}");
  await expect(line(page, 1).locator(".answer math-span")).toHaveCount(2);
  await expect(page.locator("#steps .step h4").first()).toHaveText("Set up the integral");
  await expect(page.locator("#steps .analysis").first()).toContainText("continuous");
  expect(await areas(page)).toEqual([[0, 1]]);
});

test("a function with a name of its own is explained under the answer", async ({page}) => {
  await integral(page, "0", "1", "e^-x^2");
  await solved(page);
  expect((await state(page, 1)).exact.latex).toContain("erf");
  await expect(line(page, 1).locator(".answer")).toContainText("erf(x) is the error function");
});

test("both solvers start, and no file is refused", async ({page}) => {
  // WebKit refused the packages of the second Python, and only said so here.
  const refused = [];
  page.on("console", (item) => { if (item.type() === "error") refused.push(item.text()); });
  await integral(page, "0", "1", "x^2");
  await solved(page);
  await expect.poll(() => page.evaluate(() => window.solver.hasSpare), SOLVED).toBe(true);
  expect(refused).toEqual([]);
});

test("another method can be chosen", async ({page}) => {
  await integral(page, "0", "pi", "xsin(x)");
  const buttons = page.locator(".methods button");
  await expect(buttons.nth(1)).toBeVisible(SOLVED);
  const before = await page.locator("#steps .steps-list").innerText();
  await buttons.last().click();
  await expect(buttons.last()).toHaveAttribute("aria-pressed", "true");
  expect(await page.locator("#steps .steps-list").innerText()).not.toBe(before);
});

test("an indefinite integral draws its antiderivative", async ({page}) => {
  await integral(page, "", "", "1/x");
  await solved(page);
  expect((await state(page, 1)).exact.latex).toContain("+ C");
  const drawn = await page.evaluate(() =>
    window.graph.curves.map(({fn, dashed}) => [Boolean(dashed), fn(-2) - fn(-1)]));
  expect(drawn).toHaveLength(2);
  expect(drawn[1][0]).toBe(true);
  expect(drawn[1][1]).toBeCloseTo(Math.log(2), 10);
});

test("improper and divergent integrals", async ({page}) => {
  await integral(page, "0", "inf", "e^-x");
  await page.keyboard.press("Enter");
  await integral(page, "0", "1", "1/x");
  await solved(page, 1);
  await solved(page, 2);
  expect((await state(page, 1)).exact.latex).toBe("1");
  await expect(line(page, 2).locator(".note").first()).toHaveText("Divergent");
  await expect(page.locator("#steps .analysis").first()).toContainText("Pole at x = 0");
});

test("functions and values of other lines are used, and changes reach the answer", async ({page}) => {
  await page.keyboard.type("f(t)=a t");
  await page.keyboard.press("Enter");
  await page.keyboard.type("a=2");
  await page.keyboard.press("Enter");
  await integral(page, "0", "a", "f(x)");
  await page.keyboard.press("Enter");
  await integral(page, "0", "1", "x");
  await solved(page, 3);
  await solved(page, 4);
  expect((await state(page, 3)).exact.latex).toBe("4");
  expect((await areas(page)).filter(Boolean)).toEqual([[0, 2], [0, 1]]);
  // FriCAS checks the finished answers a moment later.
  await expect.poll(() => page.evaluate(() => window.sheet.lines.some(({id}) =>
    window.solver.state(id)?.fricas?.state === "checking")), SOLVED).toBe(false);
  const kept = await page.evaluate(() => {
    window.before = window.solver.state(window.sheet.lines[3].id);
    return window.before.status;
  });
  expect(kept).toBe("done");
  await page.locator("#lines math-field").nth(1).click();
  await page.keyboard.press("End");
  await page.keyboard.press("Backspace");
  await page.keyboard.type("3");
  await expect.poll(async () => (await state(page, 3))?.exact?.latex, SOLVED).toBe("\\frac{27}{2}");
  // The other integral was not solved again.
  expect(await page.evaluate(() =>
    window.before === window.solver.state(window.sheet.lines[3].id))).toBe(true);
});

test("a changed integral never keeps the old answer", async ({page}) => {
  await integral(page, "0", "1", "x");
  await solved(page);
  await page.keyboard.press("Backspace");
  await page.keyboard.type("t");
  await expect(page.locator(".line .message")).toHaveText("x is a constant here and needs a value. The integral is over t.Add a slider");
  await expect(line(page, 1).locator(".answer")).toBeEmpty();
  expect(await areas(page)).toEqual([]);
});

test("a slow integral can be cancelled, and the next one is solved", async ({page}) => {
  // Held up in the worker, as an integral without a quick answer would be.
  await page.evaluate(() => {
    const send = Worker.prototype.postMessage;
    Worker.prototype.postMessage = function hold(message, ...rest) {
      if (message?.name === "exact" && /sin/.test(message.args[0].input_func)) return;
      send.call(this, message, ...rest);
    };
  });
  await integral(page, "0", "1", "sin(x)");
  await expect(line(page, 1).getByRole("button", {name: "Cancel"})).toBeVisible();
  // The number comes first, from the spare worker.
  await expect(line(page, 1).locator(".answer")).toContainText("Looking for an exact form", SOLVED);
  await line(page, 1).getByRole("button", {name: "Cancel"}).click();
  await expect(line(page, 1).locator(".answer")).toContainText("Cancelled.");
  await line(page, 1).locator("math-field").click();
  await page.keyboard.press("Enter");
  await integral(page, "0", "1", "x");
  await solved(page, 2);
  expect((await state(page, 1)).status).toBe("cancelled");
});

test("typing on drops the integral that is being solved", async ({page}) => {
  await page.evaluate(() => {
    const send = Worker.prototype.postMessage;
    Worker.prototype.postMessage = function hold(message, ...rest) {
      if (message?.name === "exact" && message.args[0].upper === "1") return;
      send.call(this, message, ...rest);
    };
  });
  await integral(page, "0", "1", "x^2");
  await expect.poll(async () => (await state(page, 1))?.status).toBe("solving");
  await page.evaluate(() => {
    const field = document.querySelector("#lines math-field");
    field.setValue("\\int_0^3x^2\\,dx");
    window.sheet.edit(window.sheet.lines[0].id, field.value);
  });
  await expect.poll(async () => (await state(page, 1))?.exact?.latex, SOLVED).toBe("9");
});

test("when the time runs out, there is still a number, or a plain message", async ({page}) => {
  // Each time-out starts a new Python, some of them from nothing.
  test.setTimeout(60_000 * SLOW);
  const late = {timeout: 30_000 * SLOW};
  await page.goto("./?exact=700");
  await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", {timeout: 15_000 * SLOW});
  // Neither the exact form nor the calculator's own rules ever answer.
  await page.evaluate(() => {
    const send = Worker.prototype.postMessage;
    Worker.prototype.postMessage = function hold(message, ...rest) {
      if (message?.name === "exact") return;
      send.call(this, message, ...rest);
    };
  });
  await page.waitForTimeout(100);
  await integral(page, "0", "1", "x^x");
  await page.keyboard.press("Enter");
  await integral(page, "", "", "x^x");
  await expect.poll(async () => (await state(page, 1))?.status, late).toBe("done");
  expect((await state(page, 1)).number.latex).toContain("0.78343051");
  await expect.poll(async () => (await state(page, 2))?.status, late).toBe("failed");
  await expect(line(page, 2).locator(".note.bad")).toHaveText(/^Symbolic integration exceeded 20 seconds/);
});

test("u, dv, du and v go on in the next line where the steps are narrow", async ({page}) => {
  await integral(page, "0", "1", "x e^x");
  const row = page.locator("#steps .step", {hasText: "Choose u and dv"}).first().locator(".formula");
  await expect(row.locator("math-span")).toHaveCount(4, SOLVED);
  const lines = () => row.evaluate((item) => ({
    lines: new Set([...item.children].map((part) => Math.round(part.offsetTop / 12))).size,
    cut: item.scrollWidth - item.clientWidth}));
  expect(await lines()).toEqual({lines: 1, cut: 0});
  await page.setViewportSize({width: 900, height: 700});
  await expect.poll(async () => (await lines()).lines).toBeGreaterThan(1);
  expect((await lines()).cut).toBe(0);
});
