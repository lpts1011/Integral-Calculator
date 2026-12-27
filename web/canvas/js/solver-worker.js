// Python in the background: solves integrals (python/solve_api.py).
//
// From the page: {id, name, args}. To the page: {type: "ready", labels, methods},
// {type: "loading", on} while a call waits for scipy, {type: "reply", id, value}
// and {type: "failed", id, message}, with id "start" when Python did not start.
import {loadModule, startPython} from "./python.js";

const NEEDS_SCIPY = new Set(["exact", "fallback", "numerical", "compare"]);
let pyodide = null;
let call = null;
let scipy = null;
let scipyReady = false;

// A failed load is forgotten, so a later call tries again.
function loadScipy() {
  scipy ||= loadModule(pyodide, "scipy").then(
    () => { scipyReady = true; },
    (error) => {
      scipy = null;
      throw error;
    });
  return scipy;
}

const ready = startPython().then((started) => {
  pyodide = started;
  call = pyodide.runPython(
    "import solve_api\nlambda name, args: json.dumps(getattr(solve_api, name)(*json.loads(args)))");
  const [labels, methods] = ["labels", "methods"].map((name) => JSON.parse(call(name, "[]")));
  self.postMessage({type: "ready", labels, methods});
});
ready.catch((error) => self.postMessage(
  {type: "failed", id: "start", message: String(error?.message || error)}));

self.onmessage = async ({data: {id, name, args = []}}) => {
  try {
    await ready;
    if (name === "preload") {
      await loadScipy();
    } else if (NEEDS_SCIPY.has(name) && !scipyReady) {
      self.postMessage({type: "loading", on: true});
      await loadScipy();
      self.postMessage({type: "loading", on: false});
    }
    const value = name === "preload" ? true : JSON.parse(call(name, JSON.stringify(args)));
    self.postMessage({type: "reply", id, value});
  } catch (error) {
    self.postMessage({type: "failed", id, message: String(error?.message || error)});
  }
};
