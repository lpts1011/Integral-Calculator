// Giac in the browser: beside the other engines, alone, compared, and offline.
const {test, expect} = require("@playwright/test");
const {calculate, exactLatex, fill, snapshot, waitReady} = require("./helpers");

const note = async (page) => (await snapshot(page, "summary"))?.model?.exact?.note_key;

test("Auto uses Giac where the others have no answer", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await fill(page, {func: "1/(x^8+1)"});
  await calculate(page);
  expect(await note(page)).toBe("giac_note");
  expect(await exactLatex(page)).toContain("\\sqrt{2 - \\sqrt{2}}");
  // Found late, because the textbook rules try first, but not lost to the time limit.
  await fill(page, {func: "x^3/(x^10+1)"});
  await calculate(page);
  await expect(page.locator("#error")).toBeHidden();
  expect(await note(page)).toBe("giac_note");
  // The textbook steps still come first where there are any.
  await fill(page, {func: "x*e^x"});
  await calculate(page);
  expect(await note(page)).not.toBe("giac_note");
});

test("Giac alone, and all engines compared", async ({page}) => {
  await page.goto("./");
  await waitReady(page);
  await page.locator("#more-options").click();
  await page.selectOption("#engine", "giac");
  await fill(page, {func: "x^2", lower: "0", upper: "1"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
  await expect(page.locator("#status-detail")).toContainText("Giac");
  await page.locator("#compare").click();
  await expect(page.locator("#comparison")).toContainText("4 engines agree (SymPy, Rubi rules, FriCAS, Giac).");
});

test("the calculator works when Giac cannot be loaded", async ({page}) => {
  await page.route("**/giac/**", (route) => route.abort());
  await page.goto("./");
  await waitReady(page);
  await fill(page, {func: "x^2", lower: "0", upper: "1"});
  await calculate(page);
  expect(await exactLatex(page)).toBe("\\frac{1}{3}");
  await page.locator("#more-options").click();
  await page.locator("#compare").click();
  await expect(page.locator("#comparison")).toContainText("3 engines agree (SymPy, Rubi rules, FriCAS).");
  await expect(page.locator("#comparison")).toContainText("unavailable");
});

test("Canvas has Giac, and both modes have it offline", async ({browser, baseURL}) => {
  const context = await browser.newContext({baseURL, serviceWorkers: "allow"});
  try {
    const page = await context.newPage();
    await page.goto("./");
    await waitReady(page);
    await fill(page, {func: "x^2", lower: "0", upper: "1"});
    await calculate(page);
    await page.evaluate(async () => { await navigator.serviceWorker.ready; });
    await context.setOffline(true);
    await page.goto("./");
    await waitReady(page);
    await fill(page, {func: "1/(x^8+1)"});
    await calculate(page);
    expect(await note(page)).toBe("giac_note");
    await page.locator("#transfer").click();
    const state = () => page.locator("#canvas-view").evaluate(({contentWindow: w}) =>
      w.solver?.state(w.sheet.selected)?.result?.model?.exact?.note_key);
    await expect.poll(state).toBe("giac_note");
    await expect(page.frameLocator("#canvas-view").locator('[data-part="engine"] option'))
      .toHaveText(["Auto (all, checked)", "SymPy", "Rubi rules", "FriCAS", "Giac"]);
  } finally {
    await context.close();
  }
});
