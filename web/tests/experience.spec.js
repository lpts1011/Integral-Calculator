const {test, expect} = require("@playwright/test");
const {calculate, fieldValue, fill, setField, waitReady} = require("./helpers");

async function open(page) {
  await page.goto("./");
  await waitReady(page);
}

async function example(page, func = "x^2", upper = "1") {
  await fill(page, {func, lower:"0", upper});
  await calculate(page);
}

test("two tabs keep both results, synchronize favorites and deletions and restore their own drafts", async ({page, context}) => {
  const other = await context.newPage();
  await Promise.all([open(page), open(other)]);
  await Promise.all([example(page), example(other, "x^3")]);
  const rows = p => p.locator("#entries > div");
  for (const p of [page, other]) {
    await p.locator("#history").click();
    await expect(rows(p)).toHaveCount(2);
  }
  await rows(page).filter({hasText:"1/3"}).locator("[title='Toggle favorite']").click();
  await expect(rows(other).filter({hasText:"1/3"}).locator("[aria-pressed=true]")).toBeVisible();
  other.once("dialog", d => d.accept());
  await rows(other).filter({hasText:"1/4"}).locator("[title=Delete]").click();
  await expect(rows(page)).toHaveCount(1);
  for (const [p, power] of [[page,"2"],[other,"3"]]) {
    await p.reload();
    await waitReady(p);
    expect(await fieldValue(p, "function")).toContain(power);
    await p.locator("#history").click();
    await expect(rows(p)).toHaveCount(1);
    await expect(rows(p)).toContainText("1/3");
  }
});

test("leaving an unchanged tab cannot erase another tab's unfinished input", async ({page, context}) => {
  const old = await context.newPage();
  await Promise.all([open(page), open(old)]);
  await setField(page, "function", "x+7");
  await page.locator("#function").dispatchEvent("input",{bubbles:true});
  const draft = () => page.evaluate(() => JSON.parse(localStorage.getItem("integral-studio:draft"))?.fields.function);
  await expect.poll(draft).toBe("x+7");
  await old.goto("about:blank");
  await open(old);
  expect(await fieldValue(old, "function")).toBe("x+7");
});

test("the steps window wraps a long lesson, copies its selected method and closes without losing the graph", async ({page,context}) => {
  await context.grantPermissions(["clipboard-read","clipboard-write"]);
  await page.setViewportSize({width:375,height:812});
  await open(page);
  const show = page.locator("#show-steps");
  await expect(show).toBeDisabled();
  await example(page,"exp(-x)*sin(3*x)","pi");
  const graph = await page.locator("#graph").getAttribute("src");
  await show.click();
  const reader = page.frameLocator("#steps-reader");
  const rows = reader.locator(".step");
  await expect(rows).toHaveCount(17);
  await expect(reader.locator(".formula-lines").first()).toBeVisible();
  const overflowing = frame => frame.locator(".step > div + div").evaluateAll(
    cells => cells.filter(cell => cell.scrollWidth > cell.clientWidth).length);
  await expect.poll(() => overflowing(reader)).toBe(0);
  await expect.poll(() => overflowing(page.frameLocator("#steps"))).toBe(0);
  await page.locator("#maximize-steps").click();
  await expect(page.locator("#steps-dialog")).toHaveClass(/maximized/);
  await page.locator("#copy-steps").click();
  const copied = () => page.evaluate(() => navigator.clipboard.readText());
  await expect.poll(copied).toContain("17. Simplify the result");
  expect(await copied()).toContain("\\int");
  await reader.getByRole("tab").last().click();
  await page.locator("#copy-steps").click();
  await expect.poll(copied).toContain("Numerical approximation");
  await page.keyboard.press("Escape");
  await expect(page.locator("#steps-dialog")).toBeHidden();
  expect(await page.locator("#graph").getAttribute("src") === graph).toBe(true);
  await page.locator("#reset").click();
  await expect(show).toBeDisabled();
});

test("point zoom, view history, box selection and double-click use the drawn axes", async ({page}) => {
  await open(page);
  await example(page);
  const area = page.locator("#plot-area");
  const idle = () => expect(area).not.toHaveAttribute("aria-busy","true");
  const a = await page.locator("#drag-lower").boundingBox();
  const b = await page.locator("#drag-upper").boundingBox();
  const left = a.x + a.width/2, w = b.x-a.x;
  const x = left + w/4, y = a.y + a.height/2;
  let pointerY = y;
  const readout = page.locator("#plot-readout");
  const point = async () => {
    await page.mouse.move(x+3,pointerY);
    await page.mouse.move(x,pointerY);
    const text = await readout.innerText();
    expect(text).toContain("f(x) ≈");
    const [value, f] = text.match(/-?[0-9.]+/g).map(Number);
    expect(value).toBeCloseTo(0.25,2);
    expect(f).toBeCloseTo(value*value,4);
    await expect(page.locator("#curve-point")).toBeVisible();
  };
  await point();
  // Zoom on the curve. Zooming on the middle of the axes can move the
  // point below the visible y range, where the marker must be hidden.
  await page.mouse.wheel(0,-450);
  await expect(area).toHaveClass(/zoom/);
  await idle();
  await page.mouse.move(x+1,y);
  await expect(readout).toContainText("f(x) ≈");
  await expect(page.locator("#curve-point")).toBeHidden();
  await page.locator("#home").click();
  await point();
  const marker = await page.locator("#curve-point").boundingBox();
  pointerY = marker.y + marker.height/2;
  await page.mouse.move(x,pointerY);
  await page.mouse.wheel(0,-450);
  await expect(area).toHaveClass(/zoom/);
  await idle();
  await point();
  await expect(page.locator("#drag-upper")).toHaveClass(/outside/);
  await page.locator("#drag-upper").click();
  await idle();
  await expect(page.locator("#drag-upper")).not.toHaveClass(/outside/);
  await page.locator("#view-back").click();
  await idle();
  await point();
  await page.locator("#view-next").click();
  await idle();
  await expect(page.locator("#drag-upper")).not.toHaveClass(/outside/);
  await page.mouse.dblclick(x,y);
  await expect(area).not.toHaveClass(/zoom/);
  await page.locator("#box-zoom").click();
  await page.mouse.move(x,y-45);
  await page.mouse.down();
  await page.mouse.move(left+w*0.65,y+55,{steps:4});
  await expect(page.locator("#zoom-selection")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.mouse.up();
  await expect(area).not.toHaveClass(/zoom|boxing/);
  await page.locator("#box-zoom").click();
  await page.mouse.move(x,y-45);
  await page.mouse.down();
  await page.mouse.move(left+w*0.65,y+55,{steps:4});
  await page.mouse.up();
  await idle();
  await expect(area).toHaveClass(/zoom/);
  await page.locator("#view-back").click();
  await expect(area).not.toHaveClass(/zoom/);
  await page.locator("#plus").click();
  await idle();
  await expect(page.locator("#view-next")).toBeDisabled();
  await expect(page.locator("#drag-upper")).not.toHaveClass(/outside/);
  await example(page,"x^3");
  await expect(page.locator("#view-back")).toBeDisabled();
});

test("copying steps without clipboard permission and changing the input", async ({page}) => {
  await open(page);
  await example(page);
  await page.evaluate(() => Object.defineProperty(navigator,"clipboard",{value:undefined}));
  await page.locator("#show-steps").click();
  await page.locator("#copy-steps").click();
  const text = page.locator("#steps-manual textarea");
  await expect(text).toBeVisible();
  await expect(text).toHaveValue(/\\int/);
  expect(await text.evaluate(el => el.selectionEnd - el.selectionStart === el.value.length)).toBe(true);
  await page.locator("#steps-dialog .primary").click();
  await setField(page,"function","x+5");
  await expect(page.locator("#show-steps")).toBeDisabled();
});

test("Canvas history merges across tabs, including a clear and undo", async ({page,context}) => {
  const other = await context.newPage();
  const tabs = [page, other];
  const canvas = p => p.frameLocator("#canvas-view");
  await Promise.all(tabs.map(async p => {
    await p.goto("./?mode=canvas");
    await expect(canvas(p).locator("body")).toHaveAttribute("data-engine","ready");
  }));
  await Promise.all(tabs.map((p,i) => p.locator("#canvas-view").evaluate(({contentWindow:w},power) => {
    const line = w.sheet.insert(w.sheet.lines[0].id, "\\int_0^1x^"+power+"\\,dx");
    w.sheet.select(line.id);
  }, i+2)));
  const rows = p => canvas(p).locator("#history .rows > *");
  for (const p of tabs) {
    await canvas(p).locator("#open-history").click();
    await expect(rows(p)).toHaveCount(2);
  }
  await canvas(other).locator("#clear-history").click();
  await expect(canvas(page).locator("#clear-history")).toBeDisabled();
  await canvas(other).locator("#undo-clear").click();
  await expect(rows(page)).toHaveCount(2);
});
