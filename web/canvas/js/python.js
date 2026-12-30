// Starts Python with the engine in it. Used by both workers.
//
// Everything loads from this site; Pyodide's own download address is not used.
import {loadPyodide} from "../../pyodide/pyodide.mjs";

const ROOT = new URL("../../", import.meta.url).href;
const PYODIDE = `${ROOT}pyodide/`;

const quiet = {messageCallback() {}};

export async function startPython(onProgress = () => {}) {
  onProgress("Loading Python...");
  let pyodide;
  const [, engine] = await Promise.all([
    loadPyodide({
      indexURL: PYODIDE,
      packageBaseUrl: PYODIDE,
      lockFileURL: `${PYODIDE}pyodide-lock.json`,
    }).then(runtime => {
      pyodide = runtime;
      onProgress("Loading calculator...");
      return pyodide.loadPackage(["numpy", "mpmath"], quiet);
    }),
    fetch(`${ROOT}engine.zip`).then((response) => {
      if (!response.ok) throw new Error(`engine.zip: ${response.status}`);
      return response.arrayBuffer();
    }),
  ]);
  pyodide.unpackArchive(engine, "zip", {extractDir: "/engine"});
  pyodide.runPython('import json, sys\nsys.path.insert(0, "/engine")');
  return pyodide;
}

// A failed download does not reject by itself, so see whether the module is there.
export async function loadModule(pyodide, name) {
  const errors = [];
  await pyodide.loadPackage([name], {...quiet, errorCallback: (text) => errors.push(text)});
  const found = pyodide.runPython(
    `import importlib, importlib.util\nimportlib.invalidate_caches()\nimportlib.util.find_spec("${name}") is not None`);
  if (!found) throw new Error(errors.join("\n") || `${name} could not be loaded`);
}
