const {expect, test} = require("@playwright/test");

for (const available of [true,false]) {
  test("a typed circle uses " + (available ? "Rust" : "the missing-module fallback"), async ({page}) => {
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    if (!available) await page.route("**/numerics.wasm", route => route.abort());
    await page.goto("./");
    await expect(page.locator("body")).toHaveAttribute("data-engine","ready",{timeout:15000});
    await page.locator("math-field").first().click();
    await page.keyboard.type("x^2+y^2=9");
    const shape = () => page.evaluate(() => {
      const trace = [...window.graph.traces.values()][0];
      if (!trace?.segments.length) return null;
      const {segments} = trace;
      let error = 0;
      for (let i=0; i<segments.length; i+=2) {
        error = Math.max(error, Math.abs(Math.hypot(segments[i],segments[i+1])-3));
      }
      return {rust:segments instanceof Float64Array, accurate:error < 0.001};
    });
    await expect.poll(shape).toEqual({rust:available,accurate:true});
    expect(errors).toEqual([]);
  });
}

test("redraw reuses geometry until the view, formula, limits or detail change", async ({page}) => {
  await page.goto("./");
  await expect(page.locator("body")).toHaveAttribute("data-engine","ready",{timeout:15000});
  const checks = await page.evaluate(() => {
    let calls = 0;
    const fn = x => { calls++; return Math.sin(x); };
    const equation = (x,y) => x*x+y*y-1;
    const line = {key:"a",fn,color:"navy",area:[-1,1]};
    graph.signed = "a";
    graph.setCurves([line,{key:"b",equation,color:"black"}]);
    const draw = quick => {
      calls = 0;
      graph.draw(quick);
      return {calls,trace:graph.traces.get("b")};
    };
    const first = draw(false);
    const repeat = draw(false);
    line.area = [-1,2];
    const limits = draw(false);
    const quick = draw(true);
    graph.view.x += 1;
    const pan = draw(true);
    line.fn = x => fn(x)*2;
    const changed = draw(true);
    return [repeat.calls <= 4, repeat.trace === first.trace, limits.calls > repeat.calls,
      limits.calls < first.calls, quick.trace !== limits.trace, pan.trace !== quick.trace,
      pan.calls > repeat.calls, changed.calls > repeat.calls];
  });
  expect(checks).toEqual(Array(8).fill(true));
});

test("signed shading matches the fallback at poles, roots and moving limits", async ({page}) => {
  const capture = async () => {
    await page.goto("./");
    await expect(page.locator("body")).toHaveAttribute("data-engine","ready",{timeout:15000});
    return page.evaluate(async () => {
      const {curvePath} = await import("/canvas/js/numerics.js");
      const {compile} = await import("/canvas/js/compile.js");
      const rust = !!curvePath(Math.sin,{from:-1,to:1,step:.01,low:-1,high:1,yScale:60});
      const images = [];
      graph.signed = "i";
      for (const [js,grid] of [["1/x",[1,"x","/"]],["Math.sqrt(x)",["x","sqrt"]],
                               ["Math.sin(x)",["x","sin"]]]) {
        const fn = compile([{id:1,kind:"integral",js,grid,uses:[]}]).curves.get(1);
        const line = {key:"i",color:"navy",fn};
        graph.setCurves([line]);
        for (const area of [[-2.05,2.07],[1.27,0],[-1,0.001]]) {
          line.area = area;
          graph.draw();
          images.push(document.querySelector("#graph canvas").toDataURL());
        }
      }
      return {rust,images};
    });
  };
  const fast = await capture();
  expect(fast.rust).toBe(true);
  await page.route("**/numerics.wasm", r => r.abort());
  const fallback = await capture();
  expect(fallback.rust).toBe(false);
  for (const [i,image] of fast.images.entries()) {
    expect(image === fallback.images[i], "shading case " + i).toBe(true);
  }
});
