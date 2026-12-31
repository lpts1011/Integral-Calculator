const {test,expect} = require("@playwright/test");
const SLOW = require("./slow.js");

const lines = page => page.evaluate(() => sheet.lines.map(l => l.latex));
test.beforeEach(async ({page}) => {
  await page.goto("./");
  await expect(page.locator("body")).toHaveAttribute("data-engine","ready",{timeout:15000});
});

test("switch, rename, restore and delete independent sheets", async ({page}) => {
  test.setTimeout(45000 * SLOW);
  await page.keyboard.type("a=2");
  await expect.poll(() => lines(page)).toEqual(["a=2"]);
  await page.locator("#zoom-in").click();
  const scale = await page.evaluate(() => graph.view.scale);
  await page.locator("#add-sheet").click();
  await expect.poll(() => lines(page)).toEqual([""]);
  await expect(page.locator("#undo")).toBeDisabled();
  await page.keyboard.type("x");
  await expect.poll(() => lines(page)).toEqual(["x"]);
  await page.locator("#rename-sheet").click();
  await page.locator("#sheet-name").fill("Lines");
  await page.locator("#sheet-name").press("Enter");
  await expect(page.locator("#sheet-list option:checked")).toHaveText("Lines");
  await page.locator("#sheet-list").selectOption({index:0});
  await expect.poll(() => lines(page)).toEqual(["a=2"]);
  expect(await page.evaluate(() => graph.view.scale)).toBe(scale);
  await expect(page.locator("#undo")).toBeEnabled();
  await page.evaluate(() => saver.now());
  await page.reload();
  await expect(page.locator("#sheet-list option")).toHaveCount(2);
  await page.locator("#sheet-list").selectOption({label:"Lines"});
  await expect.poll(() => lines(page)).toEqual(["x"]);
  await page.locator("#delete-sheet").click();
  await page.keyboard.press("Escape");
  await expect(page.locator("#sheet-list option")).toHaveCount(2);
  await page.locator("#delete-sheet").click();
  await page.locator("#sheet-ok").click();
  await expect.poll(() => lines(page)).toEqual(["a=2"]);
  await expect(page.locator("#delete-sheet")).toBeDisabled();
});

test("move a formula by its number and undo, redo or move by keyboard", async ({page}) => {
  await page.evaluate(() => {
    sheet.insert(sheet.selected,"x");
    sheet.remove(sheet.selected);
    sheet.insert(sheet.selected,"y=2");
    sheet.insert(sheet.lines[1].id,"y=3");
  });
  const handles = page.locator(".line-number");
  const a = await handles.first().boundingBox(), b = await handles.last().boundingBox();
  await page.mouse.move(a.x+10,a.y+6);
  await page.mouse.down();
  await page.mouse.move(b.x+10,b.y+b.height+14,{steps:6});
  await page.mouse.up();
  await expect.poll(() => lines(page)).toEqual(["y=2","y=3","x"]);
  await page.locator("#undo").click();
  await expect.poll(() => lines(page)).toEqual(["x","y=2","y=3"]);
  await page.locator("#redo").click();
  // In the first 15 ms after it got the focus MathLive takes it back. No hand is that fast.
  await page.waitForTimeout(100);
  await handles.last().press("ArrowUp");
  await expect.poll(() => lines(page)).toEqual(["y=2","x","y=3"]);
});

test("hover uses the rendered path and skips the gap at a pole",async ({page}) => {
  const result = await page.evaluate(() => {
    let calls=0;
    graph.setCurves([{key:"a",color:"navy",fn:x=>{calls++;return 1/x;}}]);
    graph.draw();
    calls=0;
    const box=graph.canvas.getBoundingClientRect();
    function hover(x,y) {
      const at=graph.toScreen(x,y);
      graph.canvas.dispatchEvent(new PointerEvent("pointermove",
        {clientX:box.left+at.x,clientY:box.top+at.y,pointerType:"mouse"}));
      return graph.canvas.classList.contains("on-curve");
    }
    return [hover(1,1),hover(0,0),calls];
  });
  expect(result).toEqual([true,false,0]);
});
