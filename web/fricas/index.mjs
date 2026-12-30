// FriCAS as a function: await loadFricas(), then evaluate(line, seconds).
// Works in a module worker and in Node.js.
import factory from "./dist/fricas.mjs";

const NODE = typeof process !== "undefined" && Boolean(process.versions?.node);
// Memory never shrinks, so a FriCAS that has grown beyond this is given up. A calculation
// itself is stopped at 600 MB (build/runtime.c).
const MOST = 4e8;
// A download that stalls must not keep the page waiting for ever.
const DOWNLOAD_MS = 180_000;
export const TIMED_OUT = "timed out";

let files = null;

async function unpacked(name, type) {
  const url = new URL(`./dist/${name}`, import.meta.url);
  let body;
  if (NODE) {
    const {readFile} = await import("node:fs/promises");
    body = new Blob([await readFile(url)]).stream();
  } else {
    const response = await fetch(url, {signal: AbortSignal.timeout(DOWNLOAD_MS)});
    if (!response.ok) throw new Error(`${name}: HTTP ${response.status}`);
    body = response.body;
  }
  return new Response(body.pipeThrough(new DecompressionStream("gzip")), {headers: {"Content-Type": type}});
}

// The compiled program and the databases are kept for a second start.
function load() {
  files ||= Promise.all([
    unpacked("fricas.wasm.gz", "application/wasm").then((response) => WebAssembly.compileStreaming(response)),
    unpacked("fricas.data.gz", "application/octet-stream").then((response) => response.arrayBuffer()),
  ]).catch((error) => {
    files = null;
    throw error;
  });
  return files;
}

function writeFiles(FS, data) {
  const bytes = new Uint8Array(data);
  let at = bytes.indexOf(10) + 1;
  for (const [name, size] of JSON.parse(new TextDecoder().decode(bytes.subarray(0, at)))) {
    const path = `/fricas/${name}`;
    FS.mkdirTree(path.slice(0, path.lastIndexOf("/")));
    FS.writeFile(path, bytes.subarray(at, at += size));
  }
}

export const prepare = async () => {
  await load();
};

export async function loadFricas() {
  const [program, data] = await load();
  const said = [];
  // Emscripten would wait for ever for an instance that there is no memory for.
  let noMemory;
  const failed = new Promise((_, reject) => { noMemory = reject; });
  const fricas = await Promise.race([failed, factory({
    print: (text) => said.push(text),
    printErr: (text) => said.push(text),
    instantiateWasm(imports, done) {
      WebAssembly.instantiate(program, imports).then(
        (instance) => done(instance, program), noMemory);
      return {};
    },
    preRun: [(module) => {
      Object.assign(module.ENV, {FRICAS: "/fricas", DAASE: "/fricas", FRICAS_INITFILE: "", HOME: "/"});
      writeFiles(module.FS, data);
    }],
  })]);
  if (!fricas._fri_boot()) throw new Error(`FriCAS did not start: ${said.slice(-5).join(" ")}`);
  const evaluate = (line, seconds) => {
    said.length = 0;
    const answer = fricas.ccall("fri_eval", "string", ["string", "number"], [line, seconds]);
    return answer === "TIMEOUT" ? TIMED_OUT : answer.startsWith("ERROR") ? null : answer;
  };
  evaluate(")set output length 245", 5);
  // `spent`: this FriCAS holds too much memory; load another one.
  return {evaluate, get spent() { return fricas._fri_heap() > MOST; }};
}
