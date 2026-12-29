const {test,expect} = require("@playwright/test");

async function open(page) {
  await page.goto("./?mode=canvas");
  const canvas = page.frameLocator("#canvas-view");
  await expect(canvas.locator("body")).toHaveAttribute("data-engine", "ready");
  return canvas;
}

const read = (page, fn) => page.frames().find(f => f.url().includes("/canvas/index.html")).evaluate(fn);
const lines = page => read(page, () => sheet.lines.map(l => l.latex));

test("a 10.4 sheet survives switching, renaming, reload and deletion of a second sheet", async ({page}) => {
  await page.addInitScript(() => {
    const key = "integral-studio:canvas";
    if (self === top && !localStorage.getItem(key)) {
      localStorage.setItem(key,JSON.stringify({version:1,sheet:{lines:[{latex:"a=2"}]},
        view:{x:0,y:0,scale:65,stretch:1}}));
    }
  });
  const c = await open(page);
  await expect(c.locator(".slider input[type=range]").first()).toHaveValue("2");
  await c.locator("#add-sheet").click();
  await expect.poll(() => lines(page)).toEqual([""]);
  await expect(c.locator("#undo")).toBeDisabled();
  await c.locator("math-field").first().click();
  await page.keyboard.type("x");
  await expect.poll(() => lines(page)).toEqual(["x"]);
  await c.locator("#rename-sheet").click();
  await c.locator("#sheet-name").fill("Lines");
  await c.locator("#sheet-name").press("Enter");
  await expect(c.locator("#sheet-list option:checked")).toHaveText("Lines");
  await c.locator("#sheet-list").selectOption({index:0});
  await expect.poll(() => lines(page)).toEqual(["a=2"]);
  expect(await read(page,()=>graph.view.scale)).toBe(65);
  await read(page,()=>saver.now());
  await page.reload();
  await expect(c.locator("#sheet-list option")).toHaveCount(2);
  await c.locator("#sheet-list").selectOption({label:"Lines"});
  await expect.poll(() => lines(page)).toEqual(["x"]);
  await c.locator("#delete-sheet").click();
  await page.keyboard.press("Escape");
  await expect(c.locator("#sheet-list option")).toHaveCount(2);
  await c.locator("#delete-sheet").click();
  await c.locator("#sheet-ok").click();
  await expect.poll(() => lines(page)).toEqual(["a=2"]);
});

test("drag and undo whole lines, then reorder with the arrow keys", async ({page}) => {
  const c = await open(page);
  await read(page,()=>{
    sheet.insert(sheet.selected,"x");
    sheet.remove(sheet.selected);
    sheet.insert(sheet.selected,"y=2");
    sheet.insert(sheet.lines[1].id,"y=3");
  });
  const handles = c.locator(".line-number");
  const a = await handles.first().boundingBox(), b = await handles.last().boundingBox();
  await page.mouse.move(a.x+10,a.y+6);
  await page.mouse.down();
  await page.mouse.move(b.x+10,b.y+6,{steps:6});
  await page.mouse.up();
  await expect.poll(() => lines(page)).toEqual(["y=2","y=3","x"]);
  await c.locator("#undo").click();
  await expect.poll(() => lines(page)).toEqual(["x","y=2","y=3"]);
  await c.locator("#redo").click();
  await handles.last().press("ArrowUp");
  await expect.poll(() => lines(page)).toEqual(["y=2","x","y=3"]);
});

for (const rust of [true,false]) {
  test("typed circle, cached redraw and pole hit testing with Rust " + rust,async ({page}) => {
    if (!rust) await page.route("**/canvas/numerics.wasm", r => r.abort());
    const c = await open(page);
    await c.locator("math-field").first().click();
    await page.keyboard.type("x^2+y^2=9");
    await expect.poll(() => read(page,()=>{
      const trace = [...graph.traces.values()][0];
      if (!trace?.segments.length) return null;
      const [x,y] = trace.segments;
      return [trace.segments instanceof Float64Array,Math.abs(Math.hypot(x,y)-3)<.001];
    })).toEqual([rust,true]);
    const result = await read(page,()=>{
      let calls=0;
      graph.setCurves([{key:"a",color:"navy",fn:x=>{calls++;return 1/x;}}]);
      graph.draw();
      calls=0;
      graph.draw();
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
}
