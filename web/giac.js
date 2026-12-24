// Giac beside Python in a worker. It is loaded with the first integral, not at the start,
// and the calculator works without it.
//
// Giac (web/giac/) is under the GNU GPL, version 3 or later.
const TIMED_OUT = "timed out";

let loading = null;
let giac = null;

async function load(pyodide) {
  const {loadGiac} = await import("./giac/src/index.mjs");
  giac = await loadGiac();
  const run = (command, seconds) => {
    try {
      giac.setTimeout(seconds);
      return giac.eval(command);
    } catch (error) {
      if (error instanceof WebAssembly.RuntimeError) {
        // This instance is lost; the next integral loads another one.
        connect(null);
        loading = null;
      }
      return /interrupt|time/i.test(String(error?.message)) ? TIMED_OUT : null;
    }
  };
  const connect = (call) => {
    const engine = pyodide.pyimport("giac_process");
    engine.connect(call);
    engine.destroy();
  };
  connect(run);
}

// Resolves when Giac is there, or when it is clear that it is not. A failed load is
// tried again with the next integral.
export function needGiac(pyodide) {
  loading ||= load(pyodide).catch((error) => {
    loading = null;
    console.warn("Giac could not be loaded:", error);
  });
  return loading;
}
