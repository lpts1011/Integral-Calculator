// Python in the background: reads lines (python/line_reader.py).
//
// From the page: {id, lines}. To the page: {type: "progress", text},
// {type: "ready"}, {type: "failed", message}, {type: "reply", id, results}.
import {startPython} from "./python.js";

let read = null;

const ready = startPython((text) => self.postMessage({type: "progress", text})).then((pyodide) => {
  read = pyodide.runPython(
    "from line_reader import read_lines\nlambda text: json.dumps(read_lines(json.loads(text)))");
  self.postMessage({type: "ready"});
}).catch((error) => self.postMessage({type: "failed", message: String(error?.message || error)}));

self.onmessage = async ({data: {id, lines}}) => {
  await ready;
  if (!read) return;
  try {
    self.postMessage({type: "reply", id, results: JSON.parse(read(JSON.stringify(lines)))});
  } catch (error) {
    self.postMessage({type: "reply", id, error: String(error?.message || error)});
  }
};
