// A sheet longer than its column stays still while its last line is typed.
const {expect, test} = require("@playwright/test");
const SLOW = require("./slow.js");

const SOLVED = {timeout: 20_000 * SLOW};

async function fill(page) {
  await page.goto("./");
  await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", SOLVED);
  await page.evaluate(() => {
    const {sheet} = window;
    let last = sheet.lines[0].id;
    for (const latex of ["\\int_0^1\\frac{x^3}{140}\\,dx", "\\int_0^1x^2\\,dx", "\\int_0^2x\\,dx",
      "a=3.2", "x^2+y^2=a", "f\\left(x\\right)=x^2", "f\\left(3\\right)", "y=8", "y=x", "y=x+1"]) {
      last = sheet.insert(last, latex).id;
    }
    sheet.add(last);
  });
  await expect(page.locator(".answer math-span")).toHaveCount(6, SOLVED);
  await expect(page.locator("body")).toHaveAttribute("data-busy", "false", SOLVED);
  // FriCAS checks the finished answers a moment later.
  await expect.poll(() => page.evaluate(() => window.sheet.lines.some(({id}) =>
    window.solver.state(id)?.fricas?.state === "checking")), SOLVED).toBe(false);
  await page.locator("#lines").evaluate((list) => { list.scrollTop = 1e6; });
}

// Watches the list at every frame: where it stands, its height and what is drawn.
const watch = (page) => page.evaluate(() => {
  const list = document.getElementById("lines");
  window.seen = {tops: [], heights: [], replaced: 0, blank: 0};
  new MutationObserver((changes) => {
    window.seen.replaced += changes.filter(({target}) => target.className === "answer").length;
  }).observe(list, {subtree: true, childList: true});
  const look = () => {
    window.seen.tops.push(list.scrollTop);
    window.seen.heights.push(list.scrollHeight);
    if ([...list.querySelectorAll(".answer math-span")].some((item) => item.offsetHeight < 5)) window.seen.blank += 1;
    requestAnimationFrame(look);
  };
  look();
});

test("typing in the last line of a long sheet moves and redraws nothing above", async ({page}) => {
  test.setTimeout(60_000 * SLOW);
  await fill(page);
  const top = await page.locator("#lines").evaluate((list) => list.scrollTop);
  expect(top).toBeGreaterThan(50);
  await page.locator("math-field").last().click();
  await page.waitForTimeout(300);
  await watch(page);
  for (const key of "y=x^2") {
    await page.keyboard.type(key);
    await page.waitForTimeout(300);
  }
  await page.waitForTimeout(400);
  const {tops, heights, replaced} = await page.evaluate(() => window.seen);
  expect(Math.min(...tops)).toBeGreaterThanOrEqual(top);
  // The line itself may grow by its exponent.
  expect(Math.max(...heights) - Math.min(...heights)).toBeLessThan(20);
  expect(replaced).toBe(0);
});

test("an integral typed at the end of a long sheet does not make it jump", async ({page}) => {
  test.setTimeout(60_000 * SLOW);
  await fill(page);
  await page.locator("math-field").last().click();
  await page.keyboard.type("int0");
  await page.keyboard.press("Tab");
  await page.keyboard.type("1");
  await page.keyboard.press("Tab");
  await page.keyboard.type("x");
  await expect(page.locator(".line").last().locator(".answer math-span").first()).toBeVisible(SOLVED);
  await expect(page.locator("body")).toHaveAttribute("data-busy", "false", SOLVED);
  await page.locator("#lines").evaluate((list) => { list.scrollTop = 1e6; });
  const top = await page.locator("#lines").evaluate((list) => list.scrollTop);
  await watch(page);
  await page.keyboard.type("^3");
  await page.waitForTimeout(1500);
  await expect(page.locator("body")).toHaveAttribute("data-busy", "false", SOLVED);
  const {tops, blank} = await page.evaluate(() => window.seen);
  expect(blank).toBe(0);
  expect(top - Math.min(...tops)).toBeLessThan(5);
});
