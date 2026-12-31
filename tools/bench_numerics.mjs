// Compare the shipped paths with the same real line reader, scale and samples.
// Run outside other test suites. Times include all output conversions, not paint.
import {execFileSync} from "node:child_process";
import {readFile} from "node:fs/promises";
import {performance} from "node:perf_hooks";
import assert from "node:assert/strict";
import {compile} from "../web/canvas/js/compile.js";
import {trace} from "../web/canvas/js/implicit.js";
import {sample} from "../web/canvas/js/sampler.js";
import {curvePath,loadNumerics} from "../web/canvas/js/numerics.js";

const view = {from:-8,to:8,low:-5,high:5,scale:60,yScale:60,step:1/120};
const examples = ["sin(x)", "sin(70*x)", "1/x", "x^2+y^2=9", "x*y=1", "(x-y)^2=0",
  "sin(x^2+y^2)=cos(x*y)", "sqrt(1-x^2-y^2)=0"];
const lines = JSON.parse(execFileSync(process.env.PYTHON || "python3", ["-B","-c",`
import sys,json
sys.path[:0]=["python/browser","python"]
from line_reader import read_lines
print(json.dumps([read_lines([dict(id=1,ascii=x,latex=x)])[0] for x in json.load(sys.stdin)]))
`], {cwd:new URL("../",import.meta.url),input:JSON.stringify(examples)}));

const plots = lines.flatMap((item,i) => {
  const {curves,equations} = compile([item]);
  const f = curves.get(1);
  if (f) return [{label:examples[i], run:fast=>fast ? curvePath(f,view) : sample(f,view),
    normalized:(out,fast)=>fast ? [...out] : out.flatMap(piece=>[...piece.flat(),NaN,NaN])}];
  assert.ok(equations.has(1), examples[i]);
  return [false,true].map(quick=>({
    label:examples[i]+(quick?" (drag)":""),
    run:()=>trace(equations.get(1),view,quick),
    normalized:out=>[out.calls,...["segments","dots","areas"].map(k=>Array.from(out[k]))],
  }));
});

function measure(plot,fast) {
  const run = () => plot.run(fast);
  for(let i=0;i<12;i++) run();
  const times = [];
  for(let i=0;i<41;i++) {
    const start = performance.now();
    run();
    times.push(performance.now()-start);
  }
  times.sort((a,b)=>a-b);
  return {ms:times[20],output:plot.normalized(run(),fast)};
}

const reference = plots.map(plot=>measure(plot,false));
assert.ok(await loadNumerics(await readFile(new URL("../web/canvas/numerics.wasm",import.meta.url))));
console.log("960 x 600, median of 41 warmed calls in ms. Every output checked against JS.");
console.log("Expression".padEnd(32),"     JS    Rust   ratio");
for(const [i,plot] of plots.entries()) {
  const a=reference[i], b=measure(plot,true);
  assert.deepEqual(b.output,a.output,plot.label);
  console.log(plot.label.padEnd(32),a.ms.toFixed(3).padStart(7),b.ms.toFixed(3).padStart(7),
    (a.ms/b.ms).toFixed(2).padStart(6)+"x");
}
