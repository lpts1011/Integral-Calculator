// The calculator's engine: the project's Python code in Pyodide, in a Web Worker.
//
// Messages from the page:
//   {type: "init"}
//   {type: "preload", id?}                  scipy, matplotlib and Giac; replies when done
//   {type: "start", id, request}
//   {type: "exact", id, context, path}
//   {type: "fallback", id, context, path}
//   {type: "numerical", id, context, method}
//   {type: "graph", id, plot, variable}
//   {type: "fricas", id, context, shown}    what FriCAS says about an answer, or
//                                          "not loaded": then fricas-load comes first
//   {type: "fricas-load", id}
//   {type: "letters", id, request}          the parameters in the function
// Messages to the page:
//   {type: "progress", text}                one of the page's status texts
//   {type: "ready", info}                   info: {methods, examples, labels, empty}
//   {type: "reply", id, value}
//   {type: "failed", id, message}           id "init" when start-up failed
//
// Everything loads from this site: Pyodide's default package address (a CDN)
// is never used, because every address below is passed explicitly.
//
// A module worker: Pyodide 314 no longer starts in a classic worker.
import {loadPyodide} from "./pyodide/pyodide.mjs";
import {needFricas, offerFricas, prepareFricas, withFricas} from "./fricas.js";
import {needGiac} from "./giac.js";

const BASE = new URL("./", self.location.href).href;
const PYODIDE = `${BASE}pyodide/`;

const STATUS = {
  python: "Loading Python…",
  calculator: "Loading calculator…",
  calculating: "Calculating…",
  numerical: "Loading numerical tools…",
  graph: "Drawing graph…",
  fricas: "Loading FriCAS…",
};
const NOT_LOADED = "not loaded";

const BOOT = `
import sys
sys.path.insert(0, "/engine")
import web_api


def _web_call(name, args):
    return getattr(web_api, name)(*args.to_py())


def _has_module(name):
    import importlib
    import importlib.util

    importlib.invalidate_caches()
    return importlib.util.find_spec(name) is not None


def _ready_info():
    return {
        "methods": web_api.methods(),
        "fixed": sorted(web_api.FIXED),
        "descriptions":web_api.info.METHOD_INFO,
        "examples": web_api.examples(),
        "labels": web_api.labels(),
        "empty": web_api.build_result_summary(None),
    }
`;

let pyodide = null;
let initPromise = null;
let scipyPromise = null;
let scipyLoaded = false;
let matplotlibPromise = null;

function post(message) {
  self.postMessage(message);
}

function progress(text) {
  post({type: "progress", text});
}

function quiet() {}

function toJs(value) {
  if (value && typeof value.toJs === "function") {
    try {
      return value.toJs({dict_converter: Object.fromEntries, create_pyproxies: false});
    } finally {
      value.destroy();
    }
  }
  return value === undefined ? null : value;
}

function callPython(name, args) {
  const call = pyodide.globals.get("_web_call");
  try {
    return toJs(call(name, args));
  } finally {
    call.destroy();
  }
}

async function init() {
  progress(STATUS.python);
  const [, engine] = await Promise.all([
    loadPyodide({
      indexURL: PYODIDE,
      packageBaseUrl: PYODIDE,
      lockFileURL: `${PYODIDE}pyodide-lock.json`,
    }).then(runtime => {
      pyodide = runtime;
      progress(STATUS.calculator);
      return pyodide.loadPackage(["numpy", "mpmath"], {messageCallback: quiet});
    }),
    fetch(`${BASE}engine.zip`).then((response) => {
      if (!response.ok) throw new Error(`engine.zip: HTTP ${response.status}`);
      return response.arrayBuffer();
    }),
  ]);
  pyodide.unpackArchive(engine, "zip", {extractDir: "/engine"});
  pyodide.runPython(BOOT);
  offerFricas(pyodide);
  const info = toJs(pyodide.runPython("_ready_info()"));
  post({type: "ready", info});
}

// loadPackage reports a failed download through errorCallback instead of
// rejecting, so check that the module is really there.
async function loadChecked(name) {
  const errors = [];
  await pyodide.loadPackage([name], {
    messageCallback: quiet,
    errorCallback: (text) => errors.push(text),
  });
  const has = pyodide.globals.get("_has_module");
  try {
    if (!has(name)) throw new Error(errors.join("\n") || `${name} could not be loaded`);
  } finally {
    has.destroy();
  }
}

// A failed load is forgotten, so a later call tries again.
function loadScipy() {
  if (!scipyPromise) {
    scipyPromise = loadChecked("scipy").then(
      () => {
        scipyLoaded = true;
      },
      (error) => {
        scipyPromise = null;
        throw error;
      }
    );
  }
  return scipyPromise;
}

function loadMatplotlib() {
  if (!matplotlibPromise) {
    matplotlibPromise = loadScipy()
      .then(() => loadChecked("matplotlib"))
      .catch((error) => {
        matplotlibPromise = null;
        throw error;
      });
  }
  return matplotlibPromise;
}

// Waits for scipy, telling the page while it does, then restores the call's status.
async function needScipy(status) {
  if (scipyLoaded) return;
  progress(STATUS.numerical);
  await loadScipy();
  progress(status);
}

// What an exact answer needs: scipy for the checks, and Giac.
async function needEngines() {
  const giac = needGiac(pyodide);
  await needScipy(STATUS.calculating);
  await giac;
}

const loadingFricas = (on) => progress(on ? STATUS.fricas : STATUS.calculating);

async function handle(message) {
  switch (message.type) {
    case "preload":
      await loadScipy();
      await loadMatplotlib();
      await needGiac(pyodide);
      // Not started before it is needed. Nothing waits for its download.
      if (message.fricas) prepareFricas();
      return true;
    case "alternatives":
      return callPython("alternatives", [Boolean(message.lesson)]);
    case "preview":
      return callPython("preview", [message.request]);
    case "compare":
      await needEngines();
      if (message.path !== "numerical") {
        loadingFricas(true);
        await needFricas(pyodide);
        loadingFricas(false);
      }
      return callPython("compare", [message.context, message.path]);
    case "fricas-load":
      await needFricas(pyodide);
      return true;
    case "fricas": {
      const said = callPython("check_with_fricas", [message.context, message.shown]);
      return said?.needs ? NOT_LOADED : said;
    }
    case "letters":
      return callPython("letters", [message.request]);
    case "start":
      return callPython("start", [message.request]);
    case "exact":
      await needEngines();
      return withFricas(
        pyodide,
        (again) => callPython("exact", [{...message.context, ...again}, message.path]),
        loadingFricas);
    case "fallback":
      await needScipy(STATUS.calculating);
      return callPython("fallback", [message.context, message.path, Boolean(message.final)]);
    case "recognize":
      return callPython("recognize", [message.context, message.candidate]);
    case "numerical":
      await needScipy(STATUS.calculating);
      return callPython("numerical", [message.context, message.method]);
    case "graph-preview":
      return callPython("graph_preview", [message.request]);
    case "graph":
      await needScipy(STATUS.graph);
      await loadMatplotlib();
      return callPython("graph_data", [message.plot, message.variable || "x", message.total, message.viewport]);
    default:
      throw new Error(`unknown message type: ${message.type}`);
  }
}

self.onmessage = async (event) => {
  const message = event.data || {};
  if (message.type === "init") {
    if (!initPromise) {
      initPromise = init().catch((error) => {
        post({type: "failed", id: "init", message: String((error && error.message) || error)});
        throw error;
      });
    }
    return;
  }
  try {
    if (!initPromise) throw new Error("the worker was not started");
    await initPromise;
    const value = await handle(message);
    if (message.id !== undefined) post({type: "reply", id: message.id, value});
  } catch (error) {
    post({type: "failed", id: message.id, message: String((error && error.message) || error)});
  }
};
