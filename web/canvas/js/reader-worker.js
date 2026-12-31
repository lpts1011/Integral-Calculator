// Python in the background: reads lines (python/line_reader.py).
//
// From the page: {id, lines} or {formula}. To the page: {type: "progress", text},
// {type: "ready"}, {type: "failed", message}, {type: "reply", id, results},
// {type: "exact", formula, exact} (python/exact_values.py).
import {startPython} from "./python.js";

let read = null;
let exact = null;

const ready = startPython((text) => self.postMessage({type: "progress", text})).then((pyodide) => {
  read = pyodide.runPython(
    "from line_reader import read_lines\nlambda text: json.dumps(read_lines(json.loads(text)))");
  exact = pyodide.runPython(
    "from exact_values import exact_value\nlambda text: json.dumps(exact_value(text))");
  self.postMessage({type: "ready"});
}).catch((error) => self.postMessage({type: "failed", message: String(error?.message || error)}));

self.onmessage = async ({data: {id, lines, formula}}) => {
  await ready;
  if (!read) return;
  if (formula !== undefined) {
    let found = null;
    try {
      found = JSON.parse(exact(formula));
    } catch {
      // The decimal stays alone.
    }
    self.postMessage({type: "exact", formula, exact: found});
    return;
  }
  try {
    self.postMessage({type: "reply", id, results: JSON.parse(read(JSON.stringify(lines)))});
  } catch (error) {
    self.postMessage({type: "reply", id, error: String(error?.message || error)});
  }
};
