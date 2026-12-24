const {test, expect} = require("@playwright/test");
const {calculate, exactLatex, fill, fieldValue, snapshot, waitReady} = require("./helpers");

const sheet = (page) => page.frameLocator("#canvas-view");
const selected = (page) => page.locator("#canvas-view").evaluate(({contentWindow: w}) =>
  w.solver?.state(w.sheet.selected)?.result?.model?.exact?.latex);

test("a conflicting slider keeps its value and both limits transfer with the function", async ({page, baseURL}) => {
  const calls = [];
  page.on("request", (req) => {
    const url = new URL(req.url());
    if (!["GET", "HEAD"].includes(req.method()) || url.origin !== new URL(baseURL).origin
        || url.pathname.startsWith("/desktop/")) calls.push([req.method(), req.url()]);
  });
  await page.goto("./?mode=canvas");
  const c = sheet(page);
  await expect(c.locator("body")).toHaveAttribute("data-engine", "ready");
  await c.locator(".line math-field").first().click();
  await page.keyboard.type("a=2", {delay: 50});
  await expect(c.locator(".line input[type=range]:visible").first()).toHaveValue("2");
  await page.locator("#integral-mode").click();
  await waitReady(page);
  await fill(page, {func:"a*x", lower:"0", upper:"a", parameters:"a=5"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{125}{2}");
  await page.locator("#transfer").click();
  await expect.poll(() => selected(page)).toBe("\\frac{125}{2}");
  await expect(c.locator(".line input[type=range]:visible").first()).toHaveValue("2");
  await page.locator("#transfer").click();
  await waitReady(page);
  expect(await fieldValue(page, "upper")).toBe("5");
  expect(await exactLatex(page)).toBe("\\frac{125}{2}");
  await page.locator("#transfer").click();
  await expect(c.locator(".line")).toHaveCount(2);
  await page.keyboard.press("Control+Shift+g");
  await expect(c.locator("body")).toHaveClass(/graph-only/);
  expect(calls).toEqual([]);
});

test("draft, previous input, history, animation and layout survive mode changes", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {func:"x^2", lower:"0", upper:"b", parameters:"b=3"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("9");
  await page.locator("#play").click();
  await expect(page.locator("#graph")).toHaveCSS("clip-path", /inset/);
  await page.locator("#play").click();
  await page.locator("#column-grip").press("ArrowRight");
  await page.locator("#reset").click();
  await page.locator("#restore").click();
  expect(await fieldValue(page, "upper")).toBe("b");
  await page.locator("#history").click();
  await page.locator("#entries [title='Toggle favorite']").click();
  await page.locator("#favorites").check();
  await page.locator("#search").fill("does not exist");
  await expect(page.locator("#entries")).toHaveText("No matches.");
  await page.locator("#search").fill("x");
  await page.locator("#entries [title='Open and calculate']").click();
  await waitReady(page);
  expect(await exactLatex(page)).toBe("9");
  await page.reload();
  await waitReady(page);
  expect(await fieldValue(page, "upper")).toBe("b");
  await expect(page.locator("#column-grip")).toHaveAttribute("aria-valuenow", "39");
  await page.locator("#history").click();
  await expect(page.locator("#entries [aria-pressed=true]")).toHaveCount(1);
});

test("Canvas opens from the shared offline cache and restores its sheet", async ({browser, baseURL}) => {
  const context = await browser.newContext({baseURL, serviceWorkers:"allow", viewport:{width:375,height:812}});
  try {
    const page = await context.newPage();
    await page.goto("./");
    await waitReady(page);
    await fill(page, {func:"x^2", lower:"0", upper:"1"});
    await calculate(page);
    await page.evaluate(async () => { await navigator.serviceWorker.ready; });
    await page.locator("#transfer").click();
    await expect.poll(() => selected(page)).toBe("\\frac{1}{3}");
    await page.locator("#integral-mode").click();
    await page.locator("#canvas-mode").click();
    await context.setOffline(true);
    await page.reload();
    await expect.poll(() => selected(page)).toBe("\\frac{1}{3}");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  } finally { await context.close(); }
});

test("an integral keeps its slider on the way from Canvas and back", async ({page}) => {
  await page.goto("./?mode=canvas");
  const c = sheet(page);
  await expect(c.locator("body")).toHaveAttribute("data-engine", "ready");
  await page.locator("#canvas-view").evaluate(({contentWindow: {sheet}}) => {
    const empty = sheet.lines[0];
    const a = sheet.insert(empty.id, "a=1");
    const line = sheet.insert(a.id, "\\int_0^{\\pi}x^2\\sin\\left(ax\\right)\\,dx");
    sheet.remove(empty.id);
    sheet.select(line.id);
  });
  await expect.poll(() => selected(page)).toBe("-4 + \\pi^{2}");
  await page.locator("#transfer").click();
  await waitReady(page);
  await expect.poll(() => exactLatex(page)).toBe("-4 + \\pi^{2}");
  expect((await fieldValue(page, "function")).replace(/[*\u22c5]/g, "")).toBe("x^2sin(ax)");
  await expect(page.locator("#parameter-a")).toHaveValue("1");
  // Unchanged, it is the same line again.
  await page.locator("#transfer").click();
  await expect(c.locator(".line")).toHaveCount(2);
  // A value of 2 set on the sheet arrives as well.
  await c.locator(".line input[type=range]:visible").first().fill("2");
  await expect.poll(() => selected(page)).toBe("- \\frac{\\pi^{2}}{2}");
  await page.locator("#transfer").click();
  await expect(page.locator("#parameter-a")).toHaveValue("2");
  await expect.poll(() => exactLatex(page)).toBe("- \\frac{\\pi^{2}}{2}");
});

test("a factor 1 from another line is not written out", async ({page}) => {
  await page.goto("./?mode=canvas");
  await expect(sheet(page).locator("body")).toHaveAttribute("data-engine", "ready");
  const written = (body) => page.locator("#canvas-view").evaluate(({contentWindow: w}, text) =>
    w.integralFields({function: text, lower: "", upper: "", variable: "x"}).function, body);
  expect(await written("sin(1*x)")).toBe(await written("sin(x)"));
  expect(await written("1*x^2+1*cos(x)")).toBe(await written("x^2+cos(x)"));
  for (const kept of ["x^1*2", "2/1*x", "x^-1*x", "11*x"]) {
    expect(await written(kept)).toContain("1");
  }
});

test("on a phone the legend stands below the graph", async ({page}) => {
  await page.setViewportSize({width: 375, height: 812});
  await page.goto("./?mode=canvas");
  const c = sheet(page);
  await expect(c.locator("body")).toHaveAttribute("data-engine", "ready");
  await expect(c.locator("#legend")).toBeHidden();
  await page.locator("#canvas-view").evaluate(({contentWindow: {sheet}}) => {
    sheet.select(sheet.insert(sheet.lines[0].id, "\\int_0^{\\pi}\\sin\\left(x\\right)\\,dx").id);
  });
  await expect(c.locator("#legend")).toHaveText(/Positive area\s*Negative area\s*Zeros/);
  const [graph, legend] = [await c.locator(".view canvas").boundingBox(), await c.locator("#legend").boundingBox()];
  expect(legend.y).toBeGreaterThanOrEqual(graph.y + graph.height - 1);
  expect(legend.x + legend.width).toBeLessThanOrEqual(375);
  expect(graph.height).toBeGreaterThan(200);
  // On a wide screen it stays in the corner of the graph.
  await page.setViewportSize({width: 1440, height: 900});
  await expect(c.locator("#legend")).toBeHidden();
});

test("desktop menus follow the workspace and defer Integral startup", async ({page}) => {
  const workers = [];
  page.on("worker", worker => workers.push(new URL(worker.url()).pathname));
  await page.goto("./?mode=canvas");
  const c = sheet(page);
  await expect(c.locator("body")).toHaveAttribute("data-engine", "ready");
  expect(workers).not.toContain("/worker.js");
  await c.locator(".line math-field").first().click();
  await page.keyboard.press("F10");
  await page.keyboard.press("ArrowRight");
  const menu = page.locator("#commands");
  await expect(menu).toContainText("New Sheet");
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await page.locator("#menubar").getByText("Mode", {exact:true}).click();
  await menu.getByText(/^Integral/).click();
  await waitReady(page);
  expect(workers).toContain("/worker.js");
  await page.setViewportSize({width:320, height:640});
  await page.locator("#menubar").getByText("View", {exact:true}).click();
  await expect(menu).toContainText("More Options");
  expect(await menu.evaluate(el => el.getBoundingClientRect().right)).toBeLessThanOrEqual(320);
  await menu.getByText("Toggle Graph Only").click();
  await expect(page.locator("body")).toHaveClass(/graph-only/);
});

test("a long derivation comes after the answer, and Cancel keeps the answer", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  const steps = async () => (await snapshot(page, "steps"))?.model?.methods?.[0]?.steps.length ?? 0;
  const start = async () => {
    await fill(page, {func: "sin(x)^5*cos(2x)^3"});
    await page.locator("#calculate").click();
    await expect(page.locator("#status")).toHaveText("Working out the steps…");
    // Already there, with the name of the engine that found it.
    expect(await exactLatex(page)).toContain("\\cos");
    expect(await steps()).toBeLessThan(4);
  };
  await start();
  await page.locator("#cancel").click();
  await expect(page.locator("#cancel")).toBeHidden();
  expect(await exactLatex(page)).toContain("\\cos");
  await start();
  await waitReady(page);
  expect(await steps()).toBeGreaterThan(20);
  expect(await exactLatex(page)).toContain("\\cos");
});

test("an answer does not wait for steps, and a new calculation does not either", async ({page}) => {
  const steps = page.frameLocator("#steps").locator("#steps-content");
  await page.goto("./");
  await waitReady(page);
  // No textbook rule solves this one, but looking for one takes seconds. A slow computer
  // recognises the value from the number instead, so only the end is the same everywhere.
  await fill(page, {func: "ln(x)/(1+x)", lower: "0", upper: "1"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("- \\frac{\\pi^{2}}{12}");
  await expect(steps).not.toContainText("Building symbolic steps");
  // Calculate stops the search for the steps of the last integral.
  await fill(page, {func: "sin(x)^5*cos(2x)^3"});
  await page.locator("#calculate").click();
  await expect(page.locator("#status")).toHaveText("Working out the steps…");
  await fill(page, {func: "x^2", lower: "0", upper: "1"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
  expect((await snapshot(page, "steps")).model.methods[0].steps.length).toBeGreaterThan(1);
});

test("on a phone Canvas keeps two rows of tools, and the rest is in the menus", async ({page}) => {
  for (const width of [390, 320]) {
    await page.setViewportSize({width, height: 844});
    await page.goto("./?mode=canvas");
    const c = sheet(page);
    await expect(c.locator("body")).toHaveAttribute("data-engine", "ready");
    for (const id of ["new", "open-history", "open-examples", "focus-graph", "open-help"]) {
      await expect(c.locator(`#${id}`)).toBeHidden();
    }
    for (const id of ["insert-integral", "undo", "redo", "open-keyboard"]) {
      await expect(c.locator(`#${id}`)).toBeVisible();
    }
    expect((await c.locator(".toolbar").boundingBox()).height).toBeLessThan(90);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    const rights = await c.locator(".toolbar .button:visible").evaluateAll((all) =>
      all.map((button) => button.getBoundingClientRect().right));
    expect(Math.max(...rights)).toBeLessThanOrEqual(width);
  }
  const c = sheet(page);
  const choose = async (menu, item) => {
    await page.locator("#menubar").getByText(menu, {exact: true}).click();
    await page.locator("#commands").getByText(item).click();
  };
  await choose("Help", "Examples");
  await expect(c.locator("#examples")).toBeVisible();
  await page.keyboard.press("Escape");
  await choose("View", "Toggle Graph Only");
  // The way back stays in sight.
  await expect(c.locator("#focus-graph")).toBeVisible();
  await c.locator("#focus-graph").click();
  await expect(c.locator("#focus-graph")).toBeHidden();
  // With room for them, all buttons are there.
  await page.setViewportSize({width: 1280, height: 800});
  await expect(c.locator("#open-history")).toBeVisible();
});
