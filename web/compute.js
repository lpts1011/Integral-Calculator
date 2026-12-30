// A trusted deployment may install a Worker-compatible port factory before
// startup. Never infer a service from browser storage or a URL parameter.
(() => {
  let factory = window.integralStudioPort;
  if (parent !== window) {
    try { factory = parent.integralStudioPort; } catch { /* foreign embed */ }
  }
  window.compute = Object.freeze({
    remote: typeof factory === "function",
    open(mode, url) {
      return this.remote ? factory(mode) : new Worker(url, {type: "module"});
    },
  });
})();
