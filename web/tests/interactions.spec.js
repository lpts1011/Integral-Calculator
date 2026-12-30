const {test, expect} = require("@playwright/test");
const {calculate, exactLatex, fieldValue, fill, waitReady} = require("./helpers");

test.beforeEach(async ({page}) => {
  await page.goto("./");
  await waitReady(page);
});

async function dragTo(page, fraction) {
  const a = await page.locator("#drag-lower").boundingBox();
  const b = await page.locator("#drag-upper").boundingBox();
  const y = b.y + b.height / 2;
  await page.mouse.move(b.x+b.width/2, y);
  await page.mouse.down();
  await page.mouse.move(a.x+a.width/2+(b.x-a.x)*fraction, y, {steps:5});
  await page.mouse.up();
  await waitReady(page);
}

test("dragging the sine limit gives an exact π/2 and mirrors a radical", async ({page}) => {
  await fill(page, {func:"sin(x)", lower:"0", upper:"pi"});
  await calculate(page);
  await dragTo(page, 0.5);
  expect(await exactLatex(page)).toBe("1");
  expect(await fieldValue(page,"upper")).toMatch(/pi|π/);
  await fill(page, {func:"x", lower:"-sqrt(2)", upper:"2"});
  await calculate(page);
  await dragTo(page, 2*Math.SQRT2/(2+Math.SQRT2));
  expect(await exactLatex(page)).toBe("0");
  expect(await fieldValue(page,"upper")).toContain("sqrt");
});

test("a moving parameter previews the curve and area without committing intermediate results", async ({page}) => {
  await fill(page, {func:"a*x", parameters:"a=2", lower:"0", upper:"a"});
  await calculate(page);
  const slider = page.locator("#parameter-rows input[type=range]");
  const change = n => slider.evaluate((el, value) => {
    el.value = String(value);
    el.dispatchEvent(new Event("input", {bubbles:true}));
  }, n);
  await change(3);
  await expect(page.locator("#plot-readout")).toContainText("Area ≈ 13.5");
  const layer = page.locator("#plot-area canvas");
  await expect(layer).toBeVisible();
  const first = await layer.evaluate(c => c.toDataURL());
  await change(3.5);
  await change(4);
  await expect(page.locator("#plot-readout")).toContainText("Area ≈ 32");
  expect(await layer.evaluate(c => c.toDataURL()) === first).toBe(false);
  expect(await exactLatex(page)).toBe("4");
  await expect(page.locator("#copy")).toBeDisabled();
  await slider.evaluate(el => el.dispatchEvent(new Event("change", {bubbles:true})));
  await waitReady(page);
  await expect(layer).toBeHidden();
  expect(await exactLatex(page)).toBe("32");
  expect(await fieldValue(page,"upper")).toBe("a");
  await page.locator("#history").click();
  await expect(page.locator("#entries > div")).toHaveCount(2);
});

test("an integrable endpoint animates both ways, but a divergent pole does not", async ({page}) => {
  for (const [lower, upper, result] of [["0","1","2"], ["1","0","-2"]]) {
    await fill(page, {func:"x^(-1/2)",lower,upper});
    await calculate(page);
    expect(await exactLatex(page)).toBe(result);
    await expect(page.locator("#play")).toBeEnabled();
    await page.selectOption("#speed", {label:"10×"});
    await page.locator("#play").click();
    await expect(page.locator("#plot-readout")).toContainText("Total: " + result);
    const a = await page.locator("#drag-lower").boundingBox();
    const b = await page.locator("#drag-upper").boundingBox();
    const quarter = Math.min(a.x,b.x) + a.width/2 + Math.abs(a.x-b.x)/4;
    await page.mouse.move(quarter, a.y + a.height/2);
    const text = await page.locator("#plot-readout").innerText();
    expect(Number(text.split("≈")[1])).toBeCloseTo(Number(result)/2, 1);
  }
  await fill(page, {func:"1/x",lower:"-1",upper:"1"});
  await calculate(page);
  await expect(page.locator("#play")).toBeDisabled();
});

test("zoom and pan replace the plotted samples and Home restores the full integral", async ({page}) => {
  await fill(page, {func:"x^2",lower:"0",upper:"3"});
  await calculate(page);
  const area = page.locator("#plot-area"), graph = page.locator("#graph");
  const src = () => graph.getAttribute("src");
  const initial = await src();
  await page.locator("#plus").click();
  await expect(area).toHaveClass(/zoom/);
  await expect(area).not.toHaveAttribute("aria-busy","true");
  const zoomed = await src();
  expect(zoomed !== initial).toBe(true);
  expect(await graph.evaluate(g=>g.style.transform)).toBe("");
  const rect = await area.boundingBox();
  const x = rect.x + rect.width/2, y = rect.y + rect.height/2;
  await page.mouse.move(x,y);
  await page.mouse.down();
  await page.mouse.move(x+40, y+10, {steps:4});
  await page.mouse.up();
  await expect(area).not.toHaveAttribute("aria-busy","true");
  expect(await src() !== zoomed).toBe(true);
  await page.locator("#plus").click();
  await page.locator("#home").click();
  expect(await src() === initial).toBe(true);
  expect(await exactLatex(page)).toBe("9");
});
