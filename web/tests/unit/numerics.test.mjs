import {test} from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {compile} from "../../canvas/js/compile.js";
import {trace} from "../../canvas/js/implicit.js";
import {sample} from "../../canvas/js/sampler.js";
import {bindGrid, curvePath, stretchEquation, loadNumerics} from "../../canvas/js/numerics.js";
import {difference} from "../../canvas/js/special.js";

const view = {from:-8, to:8, low:-5, high:5, step:1/120, scale:60, yScale:60};
const module = await readFile(new URL("../../canvas/numerics.wasm", import.meta.url));
const flat = (fn, v) => sample(fn, v).flatMap(piece => [...piece.flat(), NaN, NaN]);

// Snapshot the production fallback before loading the same module as the page.
const equations = [
  bindGrid((x,y) => difference(x*x + y*y,9), ["x","square","y","square","+",9,"difference"]),
  (x,y) => x*y,
  (x,y) => 1 / (x-y),
  (x,y) => Math.sqrt(1-x*x-y*y),
  (x,y) => (x-y)**2,
  (x,y) => difference(Math.abs(x)+Math.abs(y),Math.abs(x+y)),
  (x,y) => Math.sin(x*x+y*y)-Math.cos(x*y),
  (x,y) => Math.floor(x)-y,
];
const cases = equations.flatMap(fn => [true,false].flatMap(quick => [1,1.7].map(stretch => {
  const equation = stretchEquation(fn,stretch);
  return {equation, quick, expected:trace(equation,view,quick)};
})));
assert.equal(await loadNumerics(module),true);

test("Rust preserves the contour geometry, evaluation counts, gaps, touches and filled regions", () => {
  for (const {equation,quick,expected} of cases) {
    const result = trace(equation, view, quick);
    assert.equal(result.calls,expected.calls);
    for (const name of ["segments","dots","areas"]) {
      if (result[name].length) assert.ok(result[name] instanceof Float64Array);
      assert.deepEqual(Array.from(result[name]),expected[name]);
    }
  }
});

test("Rust matches every sample and path break at multiple scales", () => {
  const functions = [Math.sin, Math.floor, Math.tan, Math.sqrt, Math.asin, x => Math.sin(x)/x,
    x => 1/(x-Math.SQRT2), x => x < 0 ? Infinity : 1, x => Math.sin(300*x),
    x => Math.sqrt(1-x*x), x => x===0 ? 1 : NaN];
  for (const step of [1/120,1/33,1/500]) {
    const v = {...view,step};
    for (const fn of functions) assert.deepEqual([...curvePath(fn,v)],flat(fn,v));
  }
});

test("a compiled batch evaluates sliders anew and preserves the real branch", () => {
  for (const a of [2, -0.75, 0]) {
    const {curves} = compile([
      {id:1,name:"a",kind:"value",js:String(a),uses:[]},
      {id:2,kind:"curve",uses:["a"],js:"Math.pow(Math.sqrt(x),2)*U.a",
        grid:["x","sqrt","square","$a","*"]},
    ]);
    const fn = curves.get(2);
    assert.deepEqual([...curvePath(fn,view)],flat(fn,view));
  }
  const fn = bindGrid(() => { throw new Error("unexpected scalar call"); },["x",2,"/"]);
  assert.deepEqual([...curvePath(fn,view)],flat(x=>x/2,view));
});

test("an invalid stack or unbound parameter reverts to the scalar formula", () => {
  for (const grid of [["+"],["$b"],["x","x"],["x","unknown"]]) {
    const fn = bindGrid(Math.cos,grid,{});
    assert.deepEqual([...curvePath(fn,view)],flat(Math.cos,view));
  }
});
