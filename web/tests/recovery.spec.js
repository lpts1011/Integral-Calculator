// Broken workers are replaced, failed loads are retried, and touch devices
// keep one worker only.
const {test, expect} = require("@playwright/test");

const {
  ENGINE_START,
  calculate,
  exactLatex,
  fill,
  snapshot,
  statuses,
  trackWorkers,
  waitReady,
  workers,
} = require("./helpers");

const HARD = {lower: "0", upper: "1", func: "exp(-x^2)*sin(x)^3"};
const SQUARE = {lower: "0", upper: "1", func: "x^2"};

// Fails the requests for `pattern` whose 1-based numbers `fail(n)` picks.
async function failRequests(context, pattern, fail) {
  let count = 0;
  await context.route(pattern, (route) => {
    count += 1;
    if (fail(count)) return route.fulfill({status: 500, body: "broken on purpose"});
    return route.continue();
  });
  return () => count;
}

async function cancelWhileBusy(page) {
  await fill(page, HARD);
  await page.locator("#calculate").click();
  const cancel = page.locator("#cancel");
  await expect(cancel).toBeVisible();
  await cancel.click();
  await expect(page.locator("#status")).toHaveText("Cancelled", {timeout: 1000});
}

test.describe("desktop", () => {
  test("a first worker that fails to start is replaced", async ({page, context}) => {
    await trackWorkers(page);
    await failRequests(context, "**/engine.zip", (n) => n === 1);
    await page.goto("./");
    await waitReady(page);
    await expect(page.locator("#error")).toBeHidden();

    await fill(page, SQUARE);
    await calculate(page);
    expect(await exactLatex(page)).toBe("\\frac{1}{3}");
    const [first] = await workers(page);
    expect(first.failed).toBe(true);
    expect(first.terminated).toBe(true);
  });

  test("a spare that fails to start is never promoted", async ({page, context}) => {
    await trackWorkers(page);
    await failRequests(context, "**/engine.zip", (n) => n === 2);
    await page.goto("./");
    await waitReady(page);
    await expect
      .poll(async () => (await workers(page))[1] && (await workers(page))[1].failed, ENGINE_START)
      .toBe(true);

    await cancelWhileBusy(page);
    await fill(page, SQUARE);
    await calculate(page);
    expect(await exactLatex(page)).toBe("\\frac{1}{3}");
    await expect(page.locator("#error")).toBeHidden();

    const spare = (await workers(page))[1];
    expect(spare.sent).toEqual(["init"]);
    expect(spare.terminated).toBe(true);
  });

  test("a failed package load is tried again", async ({page, context}) => {
    await trackWorkers(page);
    const scipyRequests = await failRequests(context, "**/pyodide/scipy-*.whl", (n) => n === 1);
    await page.goto("./");
    await waitReady(page);
    // The spare starts once the first worker's preload has settled (here, failed).
    await expect.poll(async () => (await workers(page)).length, ENGINE_START).toBe(2);

    await fill(page, SQUARE);
    await calculate(page);
    expect(await exactLatex(page)).toBe("\\frac{1}{3}");
    await expect(page.locator("#error")).toBeHidden();
    const [first] = await workers(page);
    expect(first.sent).toContain("exact");
    // Only the preload failed; the exact call loaded scipy on its second try.
    expect(first.thrown).toEqual(["preload"]);
    expect(first.terminated).toBe(false);
    expect(scipyRequests()).toBeGreaterThanOrEqual(2);
  });

  test("after a worker error the next Calculate works", async ({page, context}) => {
    await trackWorkers(page);
    let broken = true;
    await failRequests(context, "**/pyodide/scipy-*.whl", () => broken);
    await page.goto("./");
    await waitReady(page);
    await expect.poll(async () => (await workers(page)).length, ENGINE_START).toBe(2);

    // scipy cannot load, so the exact attempt fails in the worker itself.
    await fill(page, SQUARE);
    await calculate(page);
    await expect(page.locator("#error")).toBeVisible();
    await expect(page.locator("#status")).toHaveText("Ready");
    const [first] = await workers(page);
    expect(first.thrown).toContain("exact");
    expect(first.terminated).toBe(true);

    broken = false;
    await calculate(page);
    await expect(page.locator("#error")).toBeHidden();
    expect(await exactLatex(page)).toBe("\\frac{1}{3}");
  });

  test("an indefinite integral that times out shows the desktop's error", async ({page}) => {
    await trackWorkers(page);
    await page.goto("./?exactLimit=1");
    await waitReady(page);
    await fill(page, {func: HARD.func});
    await calculate(page);
    const error = page.locator("#error");
    await expect(error).toBeVisible();
    await expect(error).toContainText(
      "Error in integration: Symbolic integration exceeded 1 seconds. Try numerical integration"
    );
    // Only the calculator's own rules were asked again: there are no limits to integrate over.
    for (const worker of await workers(page)) expect(worker.sent).not.toContain("numerical");
    // The busy worker was replaced, and the next calculation works.
    await fill(page, SQUARE);
    await calculate(page);
    await expect(error).toBeHidden();
    expect(await exactLatex(page)).toBe("\\frac{1}{3}");
  });
});

test.describe("touch device", () => {
  test.use({viewport: {width: 1024, height: 768}, isMobile: true, hasTouch: true});

  test("one worker only, and Cancel and the time limit still recover", async ({page}) => {
    await trackWorkers(page);
    await page.goto("./?exactLimit=1");
    expect(await page.evaluate(() => matchMedia("(pointer: coarse)").matches)).toBe(true);
    await waitReady(page);
    const live = async () => (await workers(page)).filter((w) => !w.terminated).length;

    // After a full calculation (so the preload is done) there is still no spare.
    await fill(page, SQUARE);
    await calculate(page);
    expect(await exactLatex(page)).toBe("\\frac{1}{3}");
    await page.waitForTimeout(2000);
    // On a slow machine even x^2 can pass the one-second limit and restart the worker.
    expect(await live()).toBe(1);
    const earlier = (await workers(page)).length - 1;

    // The time limit restarts cold: the loading steps show and do not count.
    await fill(page, HARD);
    const before = (await statuses(page)).length;
    const started = Date.now();
    await calculate(page);
    const wall = (Date.now() - started) / 1000;
    const summary = await snapshot(page, "summary");
    expect(summary.model.result.latex).toMatch(/^\\approx 0\.0975/);
    expect(summary.model.elapsed).toBeGreaterThanOrEqual(1);
    expect(summary.model.elapsed).toBeLessThan(wall - 0.5);
    expect((await statuses(page)).slice(before)).toContain("Loading Python…");
    const attempts = (await workers(page)).slice(earlier);
    expect(attempts[0].terminated).toBe(true);
    // One worker for each deadline that was hit: on a slow machine loading takes a turn too.
    expect(attempts.slice(1).some(({sent}) => sent.includes("recognize"))).toBe(true);
    expect(attempts.slice(0, -1).every(({terminated}) => terminated)).toBe(true);
    expect(attempts.length).toBeLessThanOrEqual(4);
    expect(attempts.at(-1).sent).toContain("graph");
    expect(await live()).toBe(1);

    // Cancel restarts cold too, and the next calculation waits for it.
    await cancelWhileBusy(page);
    expect(await live()).toBe(1);
    await fill(page, SQUARE);
    await calculate(page);
    expect(await exactLatex(page)).toBe("\\frac{1}{3}");
    expect(await live()).toBe(1);
  });
});
