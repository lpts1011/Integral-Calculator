// Python in the background: reads lines (python/line_reader.py) with Pyodide.
//
// From the page: {id, lines}. To the page: {type: "progress", text},
// {type: "ready"}, {type: "failed", message}, {type: "reply", id, results}.
//
// Everything loads from this site; Pyodide's own download address is not used.
import {loadPyodide} from "../pyodide/pyodide.mjs";

const ROOT = new URL("../", import.meta.url).href;
const PYODIDE = `${ROOT}pyodide/`;
let read = null;

async function start() {
  self.postMessage({type: "progress", text: "Loading Python..."});
  const pyodide = await loadPyodide({
    indexURL: PYODIDE,
    packageBaseUrl: PYODIDE,
    lockFileURL: `${PYODIDE}pyodide-lock.json`,
  });
  self.postMessage({type: "progress", text: "Loading calculator..."});
  const [, engine] = await Promise.all([
    pyodide.loadPackage(["numpy", "mpmath"], {messageCallback() {}}),
    fetch(`${ROOT}engine.zip`).then((response) => {
      if (!response.ok) throw new Error(`engine.zip: ${response.status}`);
      return response.arrayBuffer();
    }),
  ]);
  pyodide.unpackArchive(engine, "zip", {extractDir: "/engine"});
  read = pyodide.runPython(`
import json
import sys
sys.path.insert(0, "/engine")
from line_reader import read_lines
lambda text: json.dumps(read_lines(json.loads(text)))
`);
}

const ready = start().then(
  () => self.postMessage({type: "ready"}),
  (error) => self.postMessage({type: "failed", message: String(error?.message || error)}));

self.onmessage = async ({data: {id, lines}}) => {
  await ready;
  if (!read) return;
  try {
    self.postMessage({type: "reply", id, results: JSON.parse(read(JSON.stringify(lines)))});
  } catch (error) {
    self.postMessage({type: "reply", id, error: String(error?.message || error)});
  }
};
