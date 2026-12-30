// Exact coordinates of special points, with the browser's engine and with the
// desktop's. They come a moment after the numbers.
const {expect, test} = require("@playwright/test");
const SLOW = require("./slow.js");

const SOLVED = {timeout: 20_000 * SLOW};

for (const [name, port] of [["the browser", 8792], ["Integral Calculator", 8798]]) {
  test(`special points are exact with the engine of ${name}`, async ({page}) => {
    test.setTimeout(60_000 * SLOW);
    await page.goto(`http://127.0.0.1:${port}/canvas/`);
    await expect(page.locator("body")).toHaveAttribute("data-engine", "ready", SOLVED);
    await page.evaluate(() => {
      const {sheet} = window;
      const first = sheet.insert(sheet.lines[0].id, "a=2");
      const second = sheet.insert(first.id, "f\\left(x\\right)=x^2");
      sheet.insert(second.id, "y=a");
    });
    await expect.poll(() => page.evaluate(() => window.graph.curves.length)).toBe(2);
    await page.waitForTimeout(300);
    const box = await page.locator("#graph canvas").boundingBox();
    const at = await page.evaluate(() => window.graph.toScreen(1, 1));
    await page.mouse.click(box.x + at.x, box.y + at.y);
    const marks = () => page.evaluate(() =>
      window.graph.marks.map(({exact, text}) => [exact, text]).sort((a, b) => (a[1] < b[1] ? -1 : 1)));
    await expect.poll(marks, SOLVED).toEqual([
      ["", "(0, 0)"], ["(√2, 2)", "(1.4142, 2)"], ["(−√2, 2)", "(−1.4142, 2)"]]);
    // With another value of a they are worked out again.
    await page.locator("math-field").nth(1).click();
    await page.keyboard.press("End");
    await page.keyboard.press("Backspace");
    await page.keyboard.type("3");
    await expect.poll(marks, SOLVED).toEqual([
      ["", "(0, 0)"], ["(√3, 3)", "(1.7321, 3)"], ["(−√3, 3)", "(−1.7321, 3)"]]);
  });
}
