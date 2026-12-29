// One WebAssembly instance per page. The formula is synchronous and local:
// refinements can evaluate the same definitions as a click on the graph.
let kernel, evaluating;
export async function loadNumerics(bytes) {
  try {
    if (!bytes) {
      const response = await fetch(new URL("../numerics.wasm", import.meta.url));
      if (!response.ok) return false;
      bytes = await response.arrayBuffer();
    }
    const {instance} = await WebAssembly.instantiate(bytes, {
      canvas: {sin: Math.sin, cos: Math.cos, evaluate: (x, y) => evaluating(x, y)},
    });
    kernel = instance.exports;
    return true;
  } catch {
    // The original graph stays usable when Wasm or the asset is unavailable.
    return false;
  }
}

// The reader emits a bounded arithmetic subset of the scalar formula.
// Only numbers from the current sheet enter the grid. Functions, unsupported
// operators and unbound names fall back to the scalar evaluator.
const programs = new WeakMap();
const ops = new Map(["x","y","literal","+","*","/","difference","square","sqrt",
  "abs","sin","cos"].map((name, i) => [name, i]));

export function bindGrid(fn, grid, values) {
  if (!grid?.length || grid.length > 64) return fn;
  const code = new Float64Array(2 * grid.length);
  let i = 0;
  for (const token of grid) {
    const value = typeof token === "string" && token.startsWith("$") ? values[token.slice(1)] : token;
    if (typeof value === "number") {
      code[i++] = ops.get("literal");
      code[i++] = value;
    } else if (ops.has(token)) {
      code[i] = ops.get(token);
      i += 2;
    } else return fn;
  }
  programs.set(fn, {code, stretch:1});
  return fn;
}

export function stretchEquation(fn, stretch) {
  if (stretch === 1) return fn;
  const scaled = (x,y) => fn(x, y / stretch);
  const program = programs.get(fn);
  if (program) programs.set(scaled, {code:program.code, stretch});
  return scaled;
}

function buffer(slot) {
  const length = kernel.length(slot);
  if (!length) return [];
  return new Float64Array(kernel.memory.buffer, kernel.pointer(slot), length).slice();
}

function run(fn, work) {
  if (!kernel || evaluating) return null;
  evaluating = fn;
  try {
    const program = programs.get(fn);
    const address = kernel.prepare(program ? program.code.length / 2 : 0);
    if (program) new Float64Array(kernel.memory.buffer, address, program.code.length).set(program.code);
    return work(program?.stretch ?? 1);
  } catch (error) {
    // A trap can leave Rust's scratch buffers borrowed. Discard this instance.
    kernel = null;
    console.warn("Graph acceleration unavailable", error);
    return null;
  } finally {
    evaluating = null;
  }
}

export function contourPass(fn, {from, to, low, high, scale}, quick, tolerance = -1) {
  if (!kernel) return null;
  const size = 4 / scale;
  const left = Math.floor(from / size - 0.1371);
  const bottom = Math.floor(low / size - 0.2913);
  const across = Math.ceil((to - from) / size) + 2;
  const up = Math.ceil((high - low) / size) + 2;
  if (!(size > 0 && across > 0 && up > 0 && across * up <= 2_000_000)) return null;
  return run(fn, stretch => {
    const calls = kernel.contours(left, bottom, across, up, size, quick, tolerance, stretch);
    return {segments:buffer(0), dots:buffer(1), areas:buffer(2), calls};
  });
}

export function curvePath(fn, {from, to, step, yScale, low, high}) {
  if (!kernel) return null;
  const first = Math.floor(from / step);
  const count = Math.ceil(to / step) - first;
  if (!(step > 0 && count >= 0 && count <= 1_000_000)) return null;
  return run(fn, () => {
    kernel.curve(first, count, step, yScale, low, high);
    return buffer(0);
  });
}
