// Smoke tests for the built site: answers, queueing, errors, time limit,
// cancel, a narrow window and same-origin loading.
const {test, expect} = require("@playwright/test");

const {
  ENGINE_START,
  calculate,
  exactLatex,
  fieldValue,
  fill,
  snapshot,
  waitReady,
} = require("./helpers");

test("x squared", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await calculate(page);

  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
  const summary = await snapshot(page, "summary");
  expect(summary.model.elapsed).toBeGreaterThan(0);
  await expect(page.locator("#graph")).toBeVisible();
  expect(await page.locator("#graph").getAttribute("src")).toMatch(/^data:image\/svg\+xml/);
  const steps = await snapshot(page, "steps");
  expect(steps.part).toBe("steps");
  expect(steps.model.steps.length).toBeGreaterThanOrEqual(1);
  await expect(page.locator("#error")).toBeHidden();
});

test("toolbar inserts into the active field and resets to the function", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  const key = (label) => page.locator(".keys").getByText(label, {exact: true});
  await page.locator("#upper").focus();
  await key("π").click();
  expect(await fieldValue(page, "upper")).toBe("pi");
  await page.locator("#reset").click();
  await key("x²").click();
  expect(await fieldValue(page, "function")).toBe("x^2");
  await fill(page, {lower: "0", upper: "1", func: "x"});
  await page.locator("#function").focus();
  await page.keyboard.press("End");
  await key("x²").click();
  expect(await fieldValue(page, "function")).toBe("x^2");
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
});

test("help and window controls leave the input intact", async ({page}) => {
  await page.goto("./");
  await fill(page, {func: "x"});
  await page.locator("#help").click();
  await expect(page.locator("#help-dialog")).toBeVisible();
  await page.locator("#help-dialog button").click();
  await expect(page.locator("#help-dialog")).toBeHidden();
  const size = page.locator("#expand");
  await size.click();
  await expect(size).toHaveAttribute("aria-pressed", "true");
  await size.click();
  await expect(size).toHaveAttribute("aria-pressed", "false");
  expect(await fieldValue(page, "function")).toBe("x");
});

test("indefinite example", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await page.locator("#examples").selectOption({label: "∫ sin(x) dx"});

  expect(await fieldValue(page, "function")).toBe("sin(x)");
  expect(await fieldValue(page, "lower")).toBe("");
  expect(await fieldValue(page, "upper")).toBe("");
  await expect(page.locator("#method")).toHaveValue("Auto");

  await calculate(page);
  expect(await exactLatex(page)).toContain("\\cos");
});

test("queued before ready", async ({page}) => {
  await page.goto("./", {waitUntil: "domcontentloaded"});
  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await expect(page.locator("#status")).not.toHaveText("Ready", {timeout: 1});
  await page.locator("#calculate").click();
  await expect(page.locator("#cancel")).toBeVisible();
  // Still loading: the press waits in the queue instead of calculating.
  await expect(page.locator("#status")).toHaveText(/^Loading/, {timeout: 1});

  await expect.poll(() => exactLatex(page), ENGINE_START).toBe("\\frac{1}{3}");
  await expect(page.locator("#error")).toBeHidden();
});

test("bad input", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "1", func: "sin("});
  await calculate(page);

  const error = page.locator("#error");
  await expect(error).toBeVisible();
  await expect(error).toContainText("Error in integration");
  await expect(page.locator("#status")).toHaveText("Ready");

  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await calculate(page);
  await expect(error).toBeHidden();
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
});

test("shows both applications of integration by parts and collects the original integral", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {func: "exp(x)*sin(x)"});
  await calculate(page);
  const result = await snapshot(page, "summary");
  expect(result.model.steps.filter(step => step.key === "step_parts_formula")).toHaveLength(2);
  const steps = page.frameLocator("#steps");
  await expect(steps.getByText("Collect the integral terms")).toBeVisible();
});

test("Rubi rule families render through the browser calculation flow", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  const cases = [
    [{func: "sin(2*x)*cos(3*x)"}, "step_rubi_product_to_sum", "Use trigonometric product-to-sum identities"],
    [{func: "x^5*sqrt(4+3*x^3)", lower: "0", upper: "1"}, "step_rubi_binomial", "Substitute the base of the power"],
    [{func: "(x+1)/(x^2+2*x+3)^3", lower: "1", upper: "0"}, "step_rubi_reduce_quadratic", "Reduce the power of the quadratic denominator"],
    [{func: "log(3*x+4)^4/(3*x+4)"}, "step_rubi_log_substitution", "Substitute the logarithm"],
    [{func: "tan(x)^5"}, "step_rubi_reduce_trig", "Reduce the trigonometric power"],
    [{func: "csc(3*x)^5"}, "step_rubi_reduce_trig", "Reduce the trigonometric power"],
    [{func: "csc(3*x)^5", engine: "sympy"}, "step_compare_primitives", "Compare the two antiderivatives on each common interval"],
  ];
  for (const [request, key, label] of cases) {
    if (request.engine) {
      await page.click("#more-options");
      await page.selectOption("#engine", request.engine);
    }
    await fill(page, request);
    await calculate(page);
    await expect(page.locator("#error")).toBeHidden();
    const {model} = await snapshot(page, "summary");
    expect(model.steps.some(step => step.key === key), request.func).toBe(true);
    await expect(page.frameLocator("#steps").getByText(label).first()).toBeVisible();
  }
});

test("Auto labels a numerical recognition after the exact deadline", async ({page}) => {
  await page.goto("./?exactLimit=0.001");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "1", func: "atan(x)/x"});
  await calculate(page);
  const summary = await snapshot(page, "summary");
  expect(summary.model.exact.latex).toBe("G");
  expect(summary.model.exact.note_key).toBe("recognized_note");
  expect(summary.model.steps.map(step => step.key)).toEqual(["step_recognized"]);
});

test("cancel and time limit", async ({page}) => {
  await page.goto("./?exactLimit=1");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "1", func: "exp(-x^2)*sin(x)^3"});
  await calculate(page);

  // The exact attempt ran out of time, so the value is the numerical fallback.
  const summary = await snapshot(page, "summary");
  expect(summary.model.result.latex).toMatch(/^\\approx 0\.0975/);
  expect(summary.model.exact.latex).toBeUndefined();
  expect(summary.model.elapsed).toBeGreaterThanOrEqual(1);
  await expect(page.locator("#error")).toBeHidden();

  // A second run, cancelled while busy.
  await page.locator("#calculate").click();
  const cancel = page.locator("#cancel");
  await expect(cancel).toBeVisible();
  await cancel.click();
  await expect(page.locator("#status")).toHaveText("Cancelled", {timeout: 1000});
  await expect(cancel).toBeHidden();

  // The promoted spare takes the next calculation.
  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
});

test.describe("narrow window", () => {
  test.use({viewport: {width: 640, height: 812}});

  test("no horizontal overflow and Calculate reachable", async ({page}) => {
    await page.goto("./");
    await waitReady(page);
    const fits = () => page.evaluate(() => document.documentElement.scrollWidth);
    expect(await fits()).toBeLessThanOrEqual(640);
    // The names of the modes stay inside their buttons.
    expect(await page.locator("#modes nav .button").evaluateAll((all) =>
      all.filter((mode) => mode.scrollWidth > mode.clientWidth).length)).toBe(0);

    const button = page.locator("#calculate");
    await button.scrollIntoViewIfNeeded();
    await expect(button).toBeInViewport();

    // Still no overflow once a result, steps and graph are shown.
    await fill(page, {lower: "0", upper: "1", func: "x^2"});
    await calculate(page);
    expect(await exactLatex(page)).toBe("\\frac{1}{3}");
    expect(await fits()).toBeLessThanOrEqual(640);
  });
});

test("no third-party requests", async ({page, context}) => {
  const urls = [];
  context.on("request", (request) => urls.push(request.url()));
  await page.goto("./");
  await waitReady(page);
  await fill(page, {lower: "0", upper: "1", func: "x^2"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");

  const origin = new URL(page.url()).origin;
  // The worker's own requests are seen too, so the check covers Pyodide.
  expect(urls.some((url) => url.endsWith("/pyodide/pyodide.asm.wasm"))).toBe(true);
  expect(urls.some((url) => url.includes("/pyodide/scipy-"))).toBe(true);
  // The graph is a data: URL, which is not a request to any host.
  const outside = urls.filter((url) => !url.startsWith("data:") && !url.startsWith(`${origin}/`));
  expect(outside).toEqual([]);
});

test("analysis, alternative methods and browser engines", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {func: "x^2", lower: "-1", upper: "1"});
  await calculate(page);
  const steps = page.frameLocator("#steps");
  await expect(page.frameLocator("#summary").locator("#analysis")).toBeVisible();
  await expect(steps.locator(".step-why").first()).toBeVisible();
  await steps.getByRole("tab", {name: /Numerical approximation/}).click();
  await expect(steps.locator(".step-title").first()).toContainText("numerical rule");
  await page.locator("#more-options").click();
  await page.selectOption("#engine", "rubi");
  await calculate(page);
  await expect(page.frameLocator("#summary").locator("#exact")).toContainText("Rubi");
  await page.locator("#compare").click();
  await expect(page.locator("#comparison")).toContainText("engines agree");
  await fill(page, {func: "1/x^2", lower: "-1", upper: "1"});
  await calculate(page);
  expect((await snapshot(page, "summary")).model.result.text_key).toBe("divergent");
});

test("step preview, graph panels and numerical comparison", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {func: "x^2", lower: "0", upper: "1"});
  await page.locator("#more-options").click();
  await page.selectOption("#method", "Simpson");
  await page.fill("#delta", "0.25");
  await expect(page.locator("#preview")).toContainText("n = 4");
  await calculate(page);
  await expect(page.locator("#graph")).toBeVisible();
  await page.locator("#compare").click();
  await expect(page.locator("#comparison")).toContainText("Simpson", {timeout: 45000});
  await expect(page.locator("#comparison tr")).toHaveCount(11);
  await page.selectOption("#method", "Gaussian Quadrature");
  await expect(page.locator("#delta")).toBeDisabled();
});

test("a reset field does not bring the old formula back, and long exponents stay whole", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  const field = page.locator("#function");
  await field.evaluate((f) => f.focus());
  await page.waitForTimeout(200);
  await page.keyboard.type("sin(x)/x", {delay: 40});
  await page.locator("#reset").click();
  await field.evaluate((f) => f.focus());
  await page.waitForTimeout(200);
  await page.keyboard.type("x^12", {delay: 40});
  expect(await field.evaluate((f) => f.getValue("ascii-math"))).toBe("x^(12)");
});

test("special points, step functions and real forms", async ({page}) => {
  await page.goto("/");
  await waitReady(page);
  // Typed as a person would, not set by the script.
  const summary = async (lower, upper, typed) => {
    await fill(page, {lower, upper, func: ""});
    await page.locator("#function").evaluate((field) => field.focus());
    await page.waitForTimeout(200);
    await page.keyboard.type(typed, {delay: 60});
    await calculate(page);
    await expect(page.locator("#error"), typed).toHaveText("");
    const data = await snapshot(page, "summary");
    return JSON.stringify([data.model.exact, data.model.result]);
  };
  expect(await summary("0", "2", "1/sqrt(abs(x-1))")).toContain('"latex":"4"');
  expect(await summary("-1", "1", "x/sin(x)")).toContain("2.1195255");
  expect(await summary("0", "3", "floor(x)")).toContain('"latex":"3"');
  expect(await summary("0", "3", "max(x,2)")).toContain("13");
  expect(await summary("0", "3", "mod(x,2)")).toContain('"latex":"\\\\frac{5}{2}"');
  // The fraction bar takes the whole sin(x)^2, not only (x)^2.
  expect(await summary("0", "1", "sin(x)^2/(1+x^2)")).toContain("0.17844789");
  expect(await summary("0", "inf", "log(x)^2/(1+x^2)")).toMatch(/pi\^\{3\}/);
  // The calculator's own rules: a reflection, a hidden binomial, and endless steps of floor.
  expect(await summary("0", "pi/2", "1/(1+tan(x)^2017)")).toMatch(/frac\{\\\\pi\}\{4\}/);
  expect(await summary("", "", "x*(1-x)^2014")).toContain("2016");
  expect(await summary("1", "inf", "1/(floor(x)^2*ceil(x)^2)")).toContain("rules_note");
  // This used to hold the page's worker for more than half a minute.
  const started = Date.now();
  await summary("0", "1", "sin(64*x)^2");
  expect(Date.now() - started).toBeLessThan(15_000);
});

test("integrals whose derivation never ends are answered by the rules", async ({page}) => {
  test.setTimeout(120_000);
  await page.goto("./");
  await waitReady(page);
  for (const [func, lower, upper, answer] of [
    ["tan(x)*log(abs(sec(x)))", "", "", /sec/],
    ["sqrt(1-sin(2*x))", "", "", /sin/],
    ["sqrt(x/(1-x^3))", "", "", /1 - x\^\{3\}/],
    ["(1-2*x)/((1+x)^2*x^(2/3))", "", "", /x \+ 1/],
    ["exp(sin(x))", "0", "2*pi", /I_\{0\}/],
  ]) {
    await fill(page, {lower, upper, func});
    await calculate(page);
    await expect(page.locator("#error"), func).toHaveText("");
    expect(JSON.stringify((await snapshot(page, "summary")).model), func).toMatch(answer);
  }
});
