"use strict";
window.studio = (() => {
  const $ = (id) => document.getElementById(id);
  const frame = $("canvas-view");
  const child = () => frame.contentWindow;
  let editor, canvas = false, answer = "", previous, pending, roundTrip;
  let timer, draftTimer, boot, preparing = false, target = $("function");
  function notice(message) {
    clearTimeout(timer);
    $("notice").textContent = message;
    $("notice").hidden = false;
    timer = setTimeout(() => $("notice").hidden = true, 5200);
  }
  const prefix = "integral-studio:";
  function get(key) {
    try { return JSON.parse(localStorage.getItem(prefix + key)); } catch { return null; }
  }
  function put(key, value) {
    try { localStorage.setItem(prefix + key, JSON.stringify(value)); return true; }
    catch { notice("Storage unavailable. Changes may be lost when you close Studio."); }
  }
  function label({function: body, variable, lower, upper}, parameters) {
    return "∫ " + (lower || upper ? "[" + lower + ", " + upper + "] " : "")
      + body + " d" + (variable || "x") + (parameters ? " · " + parameters : "");
  }
  function snapshot() {
    const request = editor.read();
    const {method, engine, delta} = request;
    const fields = {};
    for (const [name, field] of Object.entries(editor.fields)) fields[name] = field.getValue();
    return {fields, shown: true, method, engine, delta, label: label(request, request.parameters)};
  }
  // A reload belongs to this tab. A newly opened tab inherits the latest
  // edited draft. Merely hiding an old page must never publish its inputs.
  let lastDraft;
  function readDraft(key) {
    try {
      const saved = sessionStorage.getItem(prefix + key);
      if (saved !== null) return JSON.parse(saved);
    } catch { /* Fall back to the shared draft. */ }
    return get(key);
  }
  function saveDraft(key, value) {
    try { sessionStorage.setItem(prefix + key, JSON.stringify(value)); } catch { /* Optional. */ }
    put(key, value);
  }
  function persist() {
    clearTimeout(draftTimer);
    draftTimer = null;
    const draft = snapshot();
    const key = JSON.stringify(draft);
    if (lastDraft === key) return;
    lastDraft = key;
    saveDraft("draft", draft);
  }
  function backup() {
    const current = snapshot();
    if (current.fields.function || current.fields.lower || current.fields.upper) {
      previous = current;
      saveDraft("previous", current);
      $("restore").hidden = canvas;
    }
    soon();
  }
  function soon() {
    clearTimeout(draftTimer);
    draftTimer = setTimeout(persist, 550);
  }
  function replace(input, calculate) {
    backup();
    if (document.body.classList.contains("graph-only")) $("expand").click();
    editor.apply(input);
    if (calculate) editor.calculate();
    persist();
  }
  $("restore").onclick = () => {
    const saved = previous;
    previous = null;
    saveDraft("previous", null);
    $("restore").hidden = true;
    replace(saved, false);
    $("function").focus();
  };

  let formats = [], executed = "";
  function result(input, data) {
    executed = input.label;
    answer = data.display || data.decimal || "";
    formats = [
      ["Exact answer", data.plain],
      ["Decimal", data.decimal],
      ["LaTeX", data.model.exact?.latex],
      ["Cauchy principal value", data.principal],
    ].filter(([, value]) => value);
    if (data.principal) answer += " · Cauchy principal value: " + data.principal;
    if (!formats.length && answer) formats.push(["Result", answer]);
    $("copy").disabled = !formats.length;
    if (answer) persist();
  }
  $("copy").onclick = () => {
    const dialog = $("copy-dialog");
    $("copy-tip").hidden = $("copy-value").hidden = true;
    const steps = stepsText();
    const choices = steps ? [...formats, ["All steps", steps]] : formats;
    $("copy-options").replaceChildren(...choices.map(([label, value]) => {
      const button = document.createElement("button");
      button.className = "button";
      const title = document.createElement("strong");
      title.textContent = label;
      const preview = document.createElement("span");
      preview.textContent = value;
      button.append(title, preview);
      button.setAttribute("aria-label", label);
      button.onclick = async () => {
        try {
          await navigator.clipboard.writeText(value);
          dialog.close();
          notice(label + " copied.");
        } catch {
          $("copy-tip").hidden = $("copy-value").hidden = false;
          $("copy-value").value = value;
          $("copy-value").focus();
          $("copy-value").select();
        }
      };
      return button;
    }));
    dialog.showModal();
  };

  // All the steps of the method that is chosen under the graph, as text with LaTeX.
  function stepsText() {
    const frame = $("steps");
    const data = frame.contentWindow.resultWorkspace?.snapshot();
    if (!data || frame.contentDocument.body.classList.contains("stale")) return "";
    const {model, labels} = data;
    const method = model.methods?.[model.method_index || 0];
    const steps = method?.steps || model.steps;
    if (!steps?.length) return "";
    return [executed, method?.label, ...steps.map((step, i) => [
      (i + 1) + ". " + (labels[step.key] || step.key),
      step.latex || labels[step.text_key] || step.text,
      step.why, step.detail, labels[step.note_key], labels[step.detail_key],
    ].filter(Boolean).join("\n"))].filter(Boolean).join("\n\n");
  }

  function loading(text, failed = false) {
    $("canvas-loading").hidden = false;
    $("canvas-loading").firstElementChild.textContent = text;
    $("retry").hidden = !failed;
    if (failed) clearTimeout(boot);
  }
  function startCanvas() {
    editor.shareMemory();
    loading("Starting Canvas…");
    clearTimeout(boot);
    boot = setTimeout(() => loading("Canvas is taking longer than expected.", true), 60000);
    frame.src = "canvas/index.html";
  }
  $("retry").onclick = startCanvas;
  frame.onload = () => {
    const w = child();
    if (!w.sheet) return loading("Canvas could not start. Check the connection and retry.", true);
    w.addEventListener("keydown", shortcuts, true);
    const idle = new MutationObserver(() => editor.idle());
    idle.observe(w.document.body, {attributes: true, attributeFilter: ["data-busy"]});
    const status = () => {
      const state = w.document.body.dataset.engine;
      if (state === "ready") {
        clearTimeout(boot);
        $("canvas-loading").hidden = true;
        if (pending) {
          w.openIntegral(pending);
          pending = null;
        }
      } else loading(w.document.getElementById("status").textContent, state === "failed");
    };
    w.addEventListener("engine-state", status);
    status();
  };
  function mode(next) {
    if (!next) editor.startIntegral();
    canvas = next;
    $("integral-view").hidden = next;
    $("canvas-host").hidden = !next;
    $("integral-mode").setAttribute("aria-pressed", String(!next));
    $("canvas-mode").setAttribute("aria-pressed", String(next));
    $("transfer").textContent = next ? "Open in Calculator" : "Open in Canvas";
    $("copy").hidden = next;
    $("restore").hidden = next || !previous;
    if (next) {
      window.mathVirtualKeyboard?.hide();
      if (!frame.src) startCanvas();
      else if (pending && child().document.body.dataset.engine === "ready") {
        child().openIntegral(pending);
        pending = null;
      }
    } else if (frame.src) {
      child().saver?.now();
      child().sweep?.stop();
    }
    const url = new URL(location.href);
    if (next) url.searchParams.set("mode", "canvas");
    else url.searchParams.delete("mode");
    history.replaceState(null, "", url);
    if (next) plotView.pause();
  }
  $("canvas-mode").onclick = () => mode(true);
  $("integral-mode").onclick = () => mode(false);
  $("transfer").onclick = async () => {
    if (preparing) return;
    if (canvas) {
      const request = child().chosenIntegral?.();
      if (!request) return notice("Select a valid integral on the Canvas sheet first.");
      const fields = child().integralFields(child().adjustableIntegral());
      const way = child().chosenWay();
      mode(false);
      replace({fields, shown: true, ...way}, true);
      roundTrip = {signature: editor.signature(), line: child().sheet.selected, request: JSON.stringify(request)};
      return;
    }
    const input = editor.read();
    if (!input.function.trim()) {
      $("function").focus();
      return notice("Enter a function first.");
    }
    if (!!input.lower !== !!input.upper) {
      const missing = input.lower ? "upper" : "lower";
      $(missing).focus();
      return notice("Enter the " + missing + " limit or clear both limits.");
    }
    const before = editor.signature();
    if (roundTrip?.signature === before && roundTrip.line === child().sheet.selected
        && roundTrip.request === JSON.stringify(child().chosenIntegral())) return mode(true);
    if (editor.busy()) return notice("Wait for the calculation to finish or cancel it first.");
    preparing = true;
    $("transfer").disabled = true;
    try {
      const started = await editor.prepare();
      if (canvas || before !== editor.signature()) return;
      if (started.error) return notice(started.error);
      const {method, engine, delta} = input;
      pending = {...started.transfer, method, engine, delta};
      mode(true);
    } catch (error) {
      notice("Could not open the integral. " + error.message);
    } finally {
      preparing = false;
      $("transfer").disabled = false;
    }
  };
  $("keyboard").onclick = () => {
    if (window.mathVirtualKeyboard.visible) window.mathVirtualKeyboard.hide();
    else {
      target.focus();
      window.mathVirtualKeyboard.show();
    }
  };
  // The buttons have these keys as well, in either mode.
  function keys() {
    return {
      1: "integral-mode", 2: "canvas-mode", "Shift+O": "transfer",
      "Shift+G": canvas ? "focus-graph" : "expand",
      S: canvas ? "save-graph" : "save",
      K: canvas ? "open-keyboard" : "keyboard",
      F1: canvas ? "open-help" : "help",
      ...(canvas ? {N: "add-sheet"} : {Enter: "calculate", "Shift+M": "more-options"}),
    };
  }
  function shortcuts(e) {
    if (document.querySelector("dialog[open]") || e.target.ownerDocument?.querySelector("dialog[open]")) return;
    const key = e.code;
    if (!canvas && key === "Escape" && document.body.classList.contains("graph-only")) $("expand").click();
    else {
      const letter = key === "NumpadEnter" ? "Enter" : key.replace(/^(Key|Digit)/, "");
      const shortcut = key === "F1" ? key
        : e.ctrlKey || e.metaKey ? (e.shiftKey ? "Shift+" : "") + letter
          : e.altKey && ["Digit1", "Digit2"].includes(key) ? letter : null;
      const id = shortcut && keys()[shortcut];
      if (!id) return;
      ($(id) || (canvas && frame.contentDocument?.getElementById(id)))?.click();
    }
    e.preventDefault();
    e.stopPropagation();
  }
  function connect(api) {
    editor = api;
    previous = readDraft("previous");
    const saved = readDraft("draft");
    if (saved?.fields) editor.apply(saved);
    lastDraft = JSON.stringify(snapshot());
    for (const field of Object.values(api.fields)) field.addEventListener("focusin", () => target = field);
    addEventListener("keydown", shortcuts, true);
    for (const id of ["summary", "steps"]) {
      const bind = () => $(id).contentWindow?.addEventListener("keydown", shortcuts, true);
      $(id).addEventListener("load", bind);
      bind();
    }
    const flush = () => { if (draftTimer) persist(); };
    addEventListener("pagehide", flush);
    document.addEventListener("visibilitychange", () => { if (document.hidden) flush(); });
    $("integral-view").addEventListener("input", soon);
    $("integral-view").addEventListener("change", soon);
    if (new URLSearchParams(location.search).get("mode") === "canvas") mode(true);
    else $("restore").hidden = !previous;
  }
  return {connect, snapshot, backup, result, label, notice, get, put,
    canvasBusy() { return frame.contentDocument?.body?.dataset.busy === "true"; },
    stale(value) { $("copy").disabled = !answer || value; },
    clear() { answer = ""; $("copy").disabled = true; },
  };
})();
