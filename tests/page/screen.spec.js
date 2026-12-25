const {expect, test} = require("@playwright/test");

const box = (page, name) => page.locator(name).boundingBox();
// A panel's size in percent of the working area.
const share = async (page, name, side) =>
  (100 * (await box(page, name))[side]) / (await box(page, "#app"))[side];
const fields = (page) => page.locator("#lines math-field");
const latex = (page, index = 0) =>
  fields(page).nth(index).evaluate((field) => field.getValue("latex"));
const stored = (page) => page.evaluate(() => window.sheet.lines.map((line) => line.latex));
const focused = (page) =>
  page.evaluate(() => [...document.querySelectorAll("#lines math-field")]
    .indexOf(document.activeElement));

let problems;

test.beforeEach(async ({page}) => {
  problems = [];
  page.on("pageerror", (error) => problems.push(String(error)));
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  page.on("request", (request) => {
    if (!/^(http:\/\/127\.0\.0\.1:|data:|blob:)/.test(request.url())) problems.push(request.url());
  });
  // These tests are about the page alone, so Python is left out.
  await page.route("**/reader-worker.js", (route) => route.fulfill(
    {contentType: "text/javascript", body: 'postMessage({type: "ready"});'}));
  await page.route("**/solver-worker.js", (route) => route.fulfill(
    {contentType: "text/javascript", body: ""}));
  await page.goto("/");
  await expect(page.locator("body")).toHaveAttribute("data-ready", "true");
  // MathLive takes the focus for the first line twice, 60 ms apart.
  await page.waitForTimeout(100);
});

// No errors, and nothing loaded from another address.
test.afterEach(() => expect(problems).toEqual([]));

async function drag(page, name, dx, dy) {
  const {x, y, width, height} = await box(page, name);
  await page.mouse.move(x + width / 2, y + height / 2);
  await page.mouse.down();
  await page.mouse.move(x + width / 2 + dx, y + height / 2 + dy, {steps: 5});
  await page.mouse.up();
}

test.describe("panels", () => {
  test("lines, graph and steps stand side by side, each as high as the page", async ({page}) => {
    expect(await share(page, "#bar", "width")).toBeCloseTo(27, 0);
    expect(await share(page, "#steps-panel", "width")).toBeCloseTo(34, 0);
    const panels = [];
    for (const name of ["#bar", "#graph", "#steps-panel"]) {
      expect(await share(page, name, "height")).toBeCloseTo(100, 0);
      panels.push(await box(page, name));
    }
    const [bar, graph, steps] = panels;
    expect(graph.x).toBeGreaterThanOrEqual(bar.x + bar.width - 1);
    expect(steps.x).toBeGreaterThanOrEqual(graph.x + graph.width - 1);
  });

  test("a divider drags, stops at its limits and is restored by a double-click", async ({page}) => {
    const {width} = await box(page, "#app");
    await drag(page, "#split-bar", width / 10, 0);
    expect(await share(page, "#bar", "width")).toBeCloseTo(37, 0);
    await drag(page, "#split-bar", -1200, 0);
    expect(await share(page, "#bar", "width")).toBeCloseTo(18, 0);
    await page.locator("#split-bar").dblclick();
    expect(await share(page, "#bar", "width")).toBeCloseTo(27, 0);
    // The graph always keeps a fifth of the width.
    await drag(page, "#split-steps", -1200, 0);
    expect(await share(page, "#steps-panel", "width")).toBeCloseTo(53, 0);
    expect(await share(page, "#graph", "width")).toBeCloseTo(20, 0);
    await drag(page, "#split-steps", 1200, 0);
    expect(await share(page, "#steps-panel", "width")).toBeCloseTo(20, 0);
    await page.locator("#split-steps").dblclick();
    expect(await share(page, "#steps-panel", "width")).toBeCloseTo(34, 0);
  });

  test("arrow keys move a divider", async ({page}) => {
    await page.locator("#split-steps").focus();
    await page.keyboard.press("ArrowLeft");
    expect(await share(page, "#steps-panel", "width")).toBeCloseTo(36, 0);
    await expect(page.locator("#split-steps")).toHaveAttribute("aria-valuenow", "36");
  });

  test("the steps fold away to a strip, and the graph takes their room", async ({page}) => {
    const canvas = () => page.locator("#graph canvas").evaluate((item) => ({
      wide: item.getBoundingClientRect().width,
      off: Math.abs(item.width / devicePixelRatio - item.parentElement.clientWidth)}));
    const before = await canvas();
    await page.getByRole("button", {name: "Hide the steps"}).click();
    await expect(page.locator("#steps")).toBeHidden();
    expect((await box(page, "#steps-panel")).width).toBeLessThan(40);
    await expect.poll(async () => (await canvas()).wide).toBeGreaterThan(1.7 * before.wide);
    await expect.poll(async () => (await canvas()).off).toBeLessThan(2);
    // The whole strip is a button.
    await page.locator("#steps-title").click();
    await expect(page.locator("#steps")).toBeVisible();
    expect(await share(page, "#steps-panel", "width")).toBeCloseTo(34, 0);
  });

  test("the widths and the folded steps are kept", async ({page}) => {
    const {width} = await box(page, "#app");
    await drag(page, "#split-bar", width / 20, 0);
    await page.getByRole("button", {name: "Hide the steps"}).click();
    await page.waitForTimeout(600);
    await page.reload();
    await expect(page.locator("body")).toHaveAttribute("data-ready", "true");
    await expect(page.locator("#steps")).toBeHidden();
    expect(await share(page, "#bar", "width")).toBeCloseTo(32, 0);
    await page.getByRole("button", {name: "Show the steps"}).click();
    expect(await share(page, "#steps-panel", "width")).toBeCloseTo(34, 0);
  });

  test("a layout that cannot be read is replaced by the usual one", async ({page}) => {
    await page.evaluate(() => {
      window.sheet.edit(window.sheet.lines[0].id, "x");
      window.saver.now();
      const saved = JSON.parse(localStorage.getItem("integral-canvas"));
      localStorage.setItem("integral-canvas", JSON.stringify({...saved, layout: {bar: "wide", steps: 900, closed: 1}}));
    });
    await page.reload();
    await expect(page.locator("body")).toHaveAttribute("data-ready", "true");
    expect(await share(page, "#bar", "width")).toBeCloseTo(27, 0);
    expect(await share(page, "#graph", "width")).toBeGreaterThan(19);
    await expect(page.locator("#steps")).toBeVisible();
  });

  for (const width of [800, 1000, 1440]) {
    test(`nothing is cut off in a window of ${width}`, async ({page}) => {
      await page.setViewportSize({width, height: 560});
      const cut = () => page.evaluate(() => [...document.querySelectorAll(".titlebar, #method-bar")]
        .filter((bar) => bar.offsetParent && bar.scrollWidth > bar.clientWidth + 1).length);
      await page.evaluate(() => { document.getElementById("method-bar").hidden = false; });
      expect(await cut()).toBe(0);
      const {x, width: wide} = await box(page, "#save-graph");
      const graph = await box(page, "#graph");
      // At the width of an ordinary window the buttons take one line.
      if (width >= 1000) expect((await box(page, "#graph .titlebar")).height).toBeLessThan(30);
      expect(x + wide).toBeLessThanOrEqual(graph.x + graph.width);
      await page.getByRole("button", {name: "Hide the steps"}).click();
      expect(await cut()).toBe(0);
    });
  }

  test("a narrow window stacks the panels", async ({page}) => {
    await page.setViewportSize({width: 700, height: 900});
    const [bar, graph, steps] =
      [await box(page, "#bar"), await box(page, "#graph"), await box(page, "#steps-panel")];
    for (const panel of [bar, graph, steps]) expect(panel.width).toBeGreaterThan(680);
    expect(graph.y).toBeGreaterThanOrEqual(bar.y + bar.height - 1);
    expect(steps.y).toBeGreaterThanOrEqual(graph.y + graph.height - 1);
    for (const panel of [bar, graph, steps]) expect(panel.height).toBeGreaterThan(150);
  });
});

test.describe("graph", () => {
  const view = (page) => page.evaluate(() => ({...window.graph.view}));

  test("dragging moves it, zooming keeps the point under the pointer", async ({page}) => {
    const start = await view(page);
    await drag(page, "#graph canvas", 100, 50);
    const moved = await view(page);
    expect(moved.x).toBeCloseTo(start.x - 100 / start.scale, 5);
    expect(moved.y).toBeCloseTo(start.y + 50 / start.scale, 5);
    const {x, y} = await box(page, "#graph canvas");
    // The mouse moves in whole pixels, and the canvas may start between two.
    const at = [Math.ceil(x) + 200, Math.ceil(y) + 120];
    const under = () =>
      page.evaluate(([left, top]) => window.graph.toGraph(left, top), [at[0] - x, at[1] - y]);
    await page.mouse.move(...at);
    const before = await under();
    await page.mouse.wheel(0, -240);
    await expect.poll(async () => (await view(page)).scale).toBeGreaterThan(moved.scale);
    const after = await under();
    expect(after.x).toBeCloseTo(before.x, 6);
    expect(after.y).toBeCloseTo(before.y, 6);
  });

  test("the buttons zoom and return to the start", async ({page}) => {
    const start = await view(page);
    await page.getByRole("button", {name: "Zoom in"}).click();
    expect((await view(page)).scale).toBeGreaterThan(start.scale);
    await page.getByRole("button", {name: "Zoom out"}).click();
    expect((await view(page)).scale).toBeCloseTo(start.scale, 6);
    await drag(page, "#graph canvas", 100, 50);
    await page.getByRole("button", {name: "Starting view"}).click();
    expect(await view(page)).toEqual(start);
  });
});

test.describe("toolbar", () => {
  test("keys insert at the caret and take what is before it", async ({page}) => {
    await page.keyboard.type("x");
    await page.getByRole("button", {name: "Square", exact: true}).click();
    await expect.poll(() => stored(page)).toEqual(["x^2"]);
    await page.keyboard.type("+");
    await page.getByRole("button", {name: "sin"}).click();
    await page.getByRole("button", {name: "Pi"}).click();
    await expect.poll(() => stored(page)).toEqual(["x^2+\\sin\\left(\\pi\\right)"]);
  });

  test("the status bar shows the point under the pointer", async ({page}) => {
    const {x, y, width, height} = await box(page, "#graph canvas");
    await page.mouse.move(x + width / 2 + 45, y + height / 2 - 90);
    await expect(page.locator("#pointer")).toHaveText(/^x = (1\.0\d|0\.99), y = (2\.0\d|1\.9\d)$/);
    await page.mouse.move(5, 5);
    await expect(page.locator("#pointer")).toBeEmpty();
  });
});

test.describe("lines", () => {
  test("typing stores the formula", async ({page}) => {
    await expect.poll(() => focused(page)).toBe(0);
    await page.keyboard.type("y=x^2");
    await expect.poll(() => stored(page)).toEqual(["y=x^2"]);
  });

  test("Enter adds a line below and Backspace removes an empty one", async ({page}) => {
    await page.keyboard.type("a");
    await page.keyboard.press("Enter");
    await expect(fields(page)).toHaveCount(2);
    await expect.poll(() => focused(page)).toBe(1);
    await page.keyboard.type("b");
    await page.keyboard.press("Backspace");
    await expect(fields(page)).toHaveCount(2);
    await page.keyboard.press("Backspace");
    await expect(fields(page)).toHaveCount(1);
    await expect.poll(() => focused(page)).toBe(0);
    await expect.poll(() => stored(page)).toEqual(["a"]);
  });

  test("fast typing across lines loses nothing", async ({page}) => {
    for (let i = 0; i < 10; i += 1) {
      await page.keyboard.type("ab");
      await page.keyboard.press("Enter");
    }
    await expect.poll(() => stored(page)).toEqual([...Array(10).fill("ab"), ""]);
  });

  test("Backspace in an empty line goes to the line above", async ({page}) => {
    for (const text of ["a", "b", "c"]) {
      await page.keyboard.type(text);
      await page.keyboard.press("Enter");
    }
    await fields(page).nth(1).click();
    await page.keyboard.press("Backspace");
    await page.keyboard.press("Backspace");
    await expect.poll(() => stored(page)).toEqual(["a", "c", ""]);
    await expect.poll(() => focused(page)).toBe(0);
  });

  test("Up and Down move between lines", async ({page}) => {
    await page.keyboard.type("a");
    await page.keyboard.press("Enter");
    await page.keyboard.type("b");
    await page.keyboard.press("ArrowUp");
    await expect.poll(() => focused(page)).toBe(0);
    await page.keyboard.press("ArrowDown");
    await expect.poll(() => focused(page)).toBe(1);
    expect(await page.evaluate(() => window.sheet.selected === window.sheet.lines[1].id)).toBe(true);
  });

  test("moving on at once is not undone by the editor's late focus", async ({page}) => {
    await page.keyboard.type("a");
    await page.keyboard.press("Enter");
    await page.keyboard.press("ArrowUp");
    await page.waitForTimeout(250);
    await expect.poll(() => focused(page)).toBe(0);
    await page.keyboard.type("b");
    await expect.poll(() => stored(page)).toEqual(["ab", ""]);
  });

  test("Up first moves inside a fraction", async ({page}) => {
    await page.keyboard.type("a");
    await page.keyboard.press("Enter");
    await page.keyboard.type("1/2");
    await page.keyboard.press("ArrowUp");
    await expect.poll(() => focused(page)).toBe(1);
    await page.keyboard.type("5");
    await expect.poll(async () => (await stored(page))[1]).toMatch(/^\\frac\{(15|51)\}\{?2\}?$/);
  });

  test("the dot hides and shows, x removes and Undo restores", async ({page}) => {
    await page.keyboard.type("y=x");
    const dot = page.getByRole("button", {name: "Hide the graph of line 1"});
    await dot.click();
    await expect(page.getByRole("button", {name: "Show the graph of line 1"})).toBeVisible();
    await expect(page.getByRole("button", {name: "Undo"})).toBeDisabled();
    await page.getByRole("button", {name: "Remove line 1"}).click();
    await expect.poll(() => stored(page)).toEqual([""]);
    await page.getByRole("button", {name: "Undo"}).click();
    await expect.poll(() => stored(page)).toEqual(["y=x"]);
    expect(await latex(page)).toBe("y=x");
    await expect(page.getByRole("button", {name: "Show the graph of line 1"})).toBeVisible();
  });

  for (const way of ["button", "typing"]) {
    test(`an integral from the ${way} is filled in reading order`, async ({page}) => {
      if (way === "button") await page.getByRole("button", {name: "Insert an integral"}).click();
      else await page.keyboard.type("int");
      for (const text of ["0", "1", "x^2"]) {
        await page.keyboard.type(text);
        await page.keyboard.press("Tab");
      }
      await expect.poll(() => stored(page)).toEqual(["\\int_0^1x^2\\,dx"]);
      await page.keyboard.type("t");
      await expect.poll(() => stored(page)).toEqual(["\\int_0^1x^2\\,dt"]);
    });
  }

  test("blank limits do not trap Tab", async ({page}) => {
    await page.keyboard.type("int");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    await page.keyboard.type("x/2");
    await expect.poll(async () => (await stored(page))[0]).toContain("\\frac{x}{2}");
    await page.keyboard.press("Tab");
    await page.keyboard.type("u");
    await expect.poll(async () => (await stored(page))[0]).toMatch(/du$/);
  });

  test("Space stays inside a bracket and leaves an exponent", async ({page}) => {
    await page.keyboard.type("cos(x y)+x^2 +sin(a x)");
    await expect.poll(() => latex(page)).toBe(
      "\\cos\\left(xy\\right)+x^2+\\sin\\left(ax\\right)");
  });

  for (const [typed, expected] of [
    ["sin^2(x)+1", "\\sin^2\\left(x\\right)+1"],
    ["tan^-1(x)", "\\tan^{-1}\\left(x\\right)"],
    ["log_10(x)", "\\log_{10}\\left(x\\right)"],
    ["1/log_3(x)", "\\frac{1}{\\log_3\\left(x\\right)}"],
    ["e^-(x+1)", "e^{-\\left(x+1\\right)}"],
    ["y=|x-1|+2", "y=\\left|x-1\\right|+2"],
    ["||x|-1|", "\\left|\\left|x\\right|-1\\right|"],
    ["2|x+|x||", "2\\left|x+\\left|x\\right|\\right|"],
  ]) {
    test(`${typed} is written as it is meant`, async ({page}) => {
      await page.keyboard.type(typed);
      await expect.poll(() => latex(page)).toBe(expected);
    });
  }

  test("words that contain int stay words", async ({page}) => {
    await page.keyboard.type("sin(x)");
    await expect.poll(() => stored(page)).toEqual(["\\sin\\left(x\\right)"]);
  });

  test("many lines and a long one scroll inside the bar", async ({page}) => {
    await page.evaluate(() => {
      for (let i = 0; i < 40; i += 1) window.sheet.add();
    });
    await page.keyboard.type("x+".repeat(60) + "x");
    const size = await page.evaluate(() => {
      const list = document.getElementById("lines");
      const page = document.documentElement;
      return {
        scrolls: list.scrollHeight > list.clientHeight,
        wide: list.scrollWidth - list.clientWidth,
        pageX: page.scrollWidth - page.clientWidth,
        pageY: page.scrollHeight - page.clientHeight,
      };
    });
    expect(size).toEqual({scrolls: true, wide: 0, pageX: 0, pageY: 0});
    expect(await share(page, "#bar", "width")).toBeCloseTo(27, 0);
    await expect(fields(page).last()).toBeInViewport();
  });
});

test.describe("steps", () => {
  test("only an integral has steps", async ({page}) => {
    await expect(page.locator("#steps")).toContainText("Type an integral to see its steps.");
    await page.keyboard.type("y=x^2");
    await expect(page.locator("#steps")).toContainText("Steps are available for integrals.");
    await page.keyboard.press("Enter");
    await page.keyboard.type("int");
    await expect(page.locator("#steps")).toContainText("Fill in the integral to see its steps.");
    await page.keyboard.press("ArrowUp");
  });
});
