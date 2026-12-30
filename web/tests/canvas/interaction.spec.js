// Sliders, limits dragged on the graph, equations and marked points, with the real engine.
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
const latex = (page) => page.evaluate(() => window.sheet.lines.map((item) => item.latex));
const exact = (page, number) => page.evaluate((index) => {
  const state = window.solver.state(window.sheet.lines[index].id);
  return state?.status === "done" ? state.result.model.exact.latex : null;
}, number - 1);
const marks = (page) => page.evaluate(() => window.graph.marks.map(({text}) => text).sort());
const limits = (page) => page.evaluate(() =>
  window.graph.curves.map(({area}) => area).filter(Boolean));

// A line, or an integral as [lower, upper, function].
async function type(page, ...lines) {
  for (const [i, item] of lines.entries()) {
    if (i) await page.keyboard.press("Enter");
    if (typeof item === "string") {
      await page.keyboard.type(item);
      continue;
    }
    await page.keyboard.type("int");
    for (const text of item) {
      if (text) await page.keyboard.type(text);
      await page.keyboard.press("Tab");
    }
  }
}

// The place on the page of a point of the graph.
async function place(page, x, y) {
  const box = await page.locator("#graph canvas").boundingBox();
  const at = await page.evaluate(([gx, gy]) => window.graph.toScreen(gx, gy), [x, y]);
  return [box.x + at.x, box.y + at.y];
}

// Drags from one x to another at a height without curves, and calls held() before letting go.
async function drag(page, from, to, held = async () => {}, y = -3) {
  await page.mouse.move(...await place(page, from, y));
  await page.mouse.down();
  await page.mouse.move(...await place(page, (from + to) / 2, y), {steps: 4});
  await page.mouse.move(...await place(page, to, y), {steps: 4});
  await page.evaluate(() => new Promise((done) => {
    requestAnimationFrame(() => requestAnimationFrame(done));
  }));
  await held();
  await page.mouse.up();
}

test("a slider moves curves, values and integrals, and Undo takes it back", async ({page}) => {
  await type(page, "a=2", "y=a x", "k=2a", ["0", "a", "x^2"]);
  await expect.poll(() => exact(page, 4), SOLVED).toBe("\\frac{8}{3}");
  const slider = page.getByRole("slider", {name: "Value of a"});
  await expect(slider).toHaveValue("2");
  // As a mouse does it: several inputs, then the end.
  await slider.evaluate((input) => {
    input.value = "2.7";
    input.dispatchEvent(new Event("input"));
    input.value = "3";
    input.dispatchEvent(new Event("input"));
  });
  await expect(line(page, 4).locator(".answer")).toHaveText("≈ 9");
  await expect(line(page, 3).locator(".answer")).toHaveText("= 6");
  expect((await latex(page))[0]).toBe("a=3");
  expect(await page.evaluate(() => window.graph.curves[0].fn(1))).toBe(3);
  await expect(page.locator("#steps")).toHaveClass(/stale/);
  await slider.evaluate((input) => input.dispatchEvent(new Event("change")));
  await expect.poll(() => exact(page, 4), SOLVED).toBe("9");
  await expect(page.locator("#steps")).not.toHaveClass(/stale/);
  await page.getByRole("button", {name: "Undo"}).click();
  await expect.poll(() => exact(page, 4), SOLVED).toBe("\\frac{8}{3}");
  expect((await latex(page))[0]).toBe("a=2");
  await expect(slider).toHaveValue("2");
});

test("a slider works from the keyboard, and its ends can be typed", async ({page}) => {
  await type(page, "a=2");
  const slider = page.getByRole("slider", {name: "Value of a"});
  await slider.focus();
  for (let i = 0; i < 3; i += 1) await page.keyboard.press("ArrowRight");
  await expect.poll(() => latex(page)).toEqual(["a=2.3"]);
  await page.getByLabel("Highest value of a").fill("1");
  await page.keyboard.press("Enter");
  await expect.poll(() => latex(page)).toEqual(["a=1"]);
  await expect(slider).toHaveAttribute("max", "1");
  await page.getByLabel("Lowest value of a").fill("5");
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Lowest value of a")).toHaveValue("-10");
});

test("letters without a value get sliders from a button", async ({page}) => {
  await type(page, "y=a x+b");
  await line(page, 1).getByRole("button", {name: "Add sliders"}).click();
  await expect.poll(() => latex(page)).toEqual(["y=ax+b", "a=1", "b=1"]);
  await expect(page.locator("#lines").getByRole("slider")).toHaveCount(2);
  await expect(line(page, 1).locator(".message")).toBeEmpty();
  expect(await page.evaluate(() => window.graph.curves[0].fn(2))).toBe(3);
});

test("a limit is dragged on the graph", async ({page}) => {
  await type(page, ["0", "1", "x^2"]);
  await expect.poll(() => exact(page, 1), SOLVED).toBe("\\frac{1}{3}");
  await drag(page, 1, 2.507, async () => {
    await expect(line(page, 1).locator(".answer")).toHaveText("≈ 5.20833");
    expect(await limits(page)).toEqual([[0, 2.5]]);
  });
  // The decimal is a fraction for the engine, so the answer is exact.
  await expect.poll(() => exact(page, 1), SOLVED).toBe("\\frac{125}{24}");
  expect(await latex(page)).toEqual(["\\int_0^{2.5}x^2\\,dx"]);
  await drag(page, 0, -1);
  await expect.poll(() => exact(page, 1), SOLVED).toBe("\\frac{133}{24}");
  await page.getByRole("button", {name: "Undo"}).click();
  await expect.poll(() => exact(page, 1), SOLVED).toBe("\\frac{1}{3}");
});

test("a limit that is a slider's name moves the slider", async ({page}) => {
  await type(page, "a=2", ["0", "a", "x"]);
  await expect.poll(() => exact(page, 2), SOLVED).toBe("2");
  await drag(page, 2, 4);
  await expect.poll(() => exact(page, 2), SOLVED).toBe("8");
  expect(await latex(page)).toEqual(["a=4", "\\int_0^{a}x\\,dx"]);
});

test("no number is shown while the integral is divergent", async ({page}) => {
  await type(page, ["1", "2", "1/x"]);
  await expect.poll(() => exact(page, 1), SOLVED).toContain("log");
  await drag(page, 1, -2, async () => {
    await expect(line(page, 1).locator(".answer")).toHaveText("Let go to calculate.");
  });
  await expect(line(page, 1).locator(".note").first()).toHaveText("Divergent", SOLVED);
});

test("an older reading does not undo a drag", async ({page}) => {
  await type(page, "a=2", "y=a x");
  // Not y = a, which is a curve as well and is read while the x is typed.
  await expect.poll(() => page.evaluate(() => window.graph.curves[0]?.fn(1) - window.graph.curves[0]?.fn(0))).toBe(2);
  const slider = page.getByRole("slider", {name: "Value of a"});
  // The sheet is read again just before the drag begins.
  await line(page, 2).locator("math-field").click();
  await page.keyboard.press("End");
  await page.keyboard.type("+1");
  await page.waitForTimeout(110);
  await slider.evaluate((input) => {
    input.value = "5";
    input.dispatchEvent(new Event("input"));
  });
  const seen = await page.evaluate(async () => {
    const values = new Set();
    for (let i = 0; i < 40; i += 1) {
      await new Promise(requestAnimationFrame);
      values.add(window.graph.curves[0].fn(1) - window.graph.curves[0].fn(0));
    }
    return [...values];
  });
  expect(seen.at(-1)).toBe(5);
  expect(seen.length).toBeLessThanOrEqual(2);
  await slider.evaluate((input) => input.dispatchEvent(new Event("change")));
  await expect.poll(() => page.evaluate(() => window.graph.curves[0].fn(1))).toBe(6);
});

test("equations are drawn, and a click shows a curve's special points", async ({page}) => {
  await type(page, "x^2+y^2=4", "y=x");
  await expect.poll(() => page.evaluate(() => window.graph.curves.length)).toBe(2);
  await page.mouse.click(...await place(page, 2 * Math.cos(2), 2 * Math.sin(2)));
  await expect.poll(() => marks(page)).toEqual(
    ["(0, 2)", "(0, −2)", "(1.4142, 1.4142)", "(2, 0)", "(−1.4142, −1.4142)", "(−2, 0)"]);
  // The selected line, and so the steps, stay.
  await expect(line(page, 2)).toHaveClass(/selected/);
  await page.getByRole("button", {name: "Hide the graph of line 2"}).click();
  await expect.poll(async () => (await marks(page)).length).toBe(4);
  await page.mouse.click(...await place(page, 5, 3));
  await expect.poll(() => marks(page)).toEqual([]);
});

test("a point's box is on top while the pointer is over it", async ({page}) => {
  await type(page, "sin(x)", "sin(x)+x/50");
  await expect.poll(() => page.evaluate(() => window.graph.curves.length)).toBe(2);
  await page.mouse.click(...await place(page, 1, Math.sin(1)));
  await expect.poll(async () => (await marks(page)).includes("(1.5708, 1)")).toBe(true);
  // A pixel of the box's yellow beside the point, after the pointer comes near.
  await page.mouse.move(...await place(page, Math.PI / 2, 1));
  const yellow = await page.evaluate(() => {
    const {canvas, ratio} = window.graph;
    const at = window.graph.toScreen(Math.PI / 2, 1);
    const {data} = canvas.getContext("2d").getImageData(
      (at.x + 12) * ratio, (at.y - 24) * ratio, 4, 4);
    return [...data.slice(0, 3)];
  });
  expect(yellow).toEqual([255, 255, 225]);
});

test("a press on a limit that does not move changes nothing", async ({page}) => {
  await type(page, ["0", "pi", "sin(x)"]);
  await expect.poll(() => exact(page, 1), SOLVED).toBe("2");
  const before = await latex(page);
  await page.mouse.click(...await place(page, Math.PI, -2));
  await page.waitForTimeout(100);
  expect(await latex(page)).toEqual(before);
  // The last change is still the typing.
  await page.getByRole("button", {name: "Undo"}).click();
  await expect.poll(() => latex(page)).not.toEqual(before);
});

test("dragging stays smooth while an integral is being solved", async ({page}) => {
  test.skip(SLOW > 1, "measures the computer");
  // The solver is really busy: Python works on the last one for seconds.
  await type(page, "x^2+y^2=9", "y=2sin(x)", "a=2", "y=a cos(x)", ["0", "a", "x^2"],
    ["0", "1", "sin(x^3)ln(x)e^(x^2)"]);
  const solving = () => page.evaluate(() =>
    window.solver.state(window.sheet.lines[5].id)?.status === "solving");
  await expect.poll(solving, SOLVED).toBe(true);
  const slider = page.getByRole("slider", {name: "Value of a"});
  const measured = await slider.evaluate(async (input) => {
    const times = [];
    const busy = [];
    let last = await new Promise(requestAnimationFrame);
    for (let i = 0; i < 90; i += 1) {
      input.value = String(-4 + i / 10);
      input.dispatchEvent(new Event("input"));
      const now = await new Promise(requestAnimationFrame);
      times.push(now - last);
      busy.push(window.solver.state(window.sheet.lines[5].id).status === "solving");
      last = now;
    }
    input.dispatchEvent(new Event("change"));
    times.sort((a, b) => a - b);
    return {most: times[80], worst: times.at(-1), busy: busy.filter(Boolean).length};
  });
  console.log(`      nine frames in ten within ${measured.most.toFixed(1)} ms, `
    + `the longest ${measured.worst.toFixed(1)} ms, solving during ${measured.busy} of 90`);
  expect(measured.busy).toBeGreaterThan(60);
  expect(measured.most).toBeLessThan(25);
});

test("a refresh between typing a slider bound and Enter preserves the edit", async ({page}) => {
  await page.evaluate(async () => {
    const {Slider} = await import("/canvas/js/slider.js");
    const slider = new Slider({
      onMove: value => { window.moved = value; }, onDone: () => {}, onRange: () => {},
    });
    document.body.append(slider.element);
    window.refreshSlider = () => slider.show("a",2.3);
    window.refreshSlider();
  });
  const end = page.getByLabel("Highest value of a");
  await end.fill("1");
  await page.evaluate(() => window.refreshSlider());
  await expect(end).toHaveValue("1");
  await end.press("Enter");
  expect(await page.evaluate(() => window.moved)).toBe("1");
});
