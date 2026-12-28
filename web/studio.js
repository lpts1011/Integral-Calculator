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
    try { localStorage.setItem(prefix + key, JSON.stringify(value)); }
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
    return {fields, method, engine, delta, label: label(request, request.parameters)};
  }
  function persist() {
    clearTimeout(draftTimer);
    put("draft", snapshot());
  }
  function backup() {
    const current = snapshot();
    if (current.fields.function || current.fields.lower || current.fields.upper) {
      previous = current;
      put("previous", current);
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
    put("previous", null);
    $("restore").hidden = true;
    replace(saved, false);
    $("function").focus();
  };

  let records = get("history");
  if (!Array.isArray(records)) records = [];
  function saveRecords() {
    put("history", records);
    if ($("records").open) showHistory();
  }
  let formats = [];
  function result(input, data) {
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
    if (!answer) return;
    const at = records.findIndex((r) => r.label === input.label && r.method === input.method
      && r.engine === input.engine && r.delta === input.delta);
    const favorite = at >= 0 && records.splice(at, 1)[0].favorite;
    records.unshift({...input, time: Date.now(), answer, favorite});
    if (records.length > 200) {
      let index = records.findLastIndex((r) => !r.favorite);
      records.splice(index, 1);
    }
    saveRecords();
    persist();
  }
  function showHistory() {
    const query = $("search").value.trim().toLowerCase();
    const list = $("entries");
    list.replaceChildren();
    for (const item of records) {
      const date = new Date(item.time);
      const when = date.toLocaleString();
      const title = item.label + " = " + item.answer;
      const detail = when + " · " + item.method + (item.engine !== "auto" ? " · " + item.engine : "");
      if ($("favorites").checked && !item.favorite) continue;
      if (!(title + " " + detail + " " + date.toISOString()).toLowerCase().includes(query)) continue;
      const row = document.createElement("div");
      list.append(row);
      function button(text, name, action) {
        const b = document.createElement("button");
        b.type = "button";
        b.title = name;
        b.textContent = text;
        b.onclick = action;
        row.append(b);
        return b;
      }
      button(item.favorite ? "★" : "☆", "Toggle favorite", () => {
        item.favorite = !item.favorite;
        saveRecords();
      }).setAttribute("aria-pressed", String(item.favorite));
      const load = button(title, "Open and calculate", () => {
        $("records").close();
        replace(item, true);
      });
      const small = document.createElement("small");
      small.textContent = detail;
      load.append(small);
      button("×", "Delete", () => {
        if (!confirm("Delete this calculation from history?")) return;
        records.splice(records.indexOf(item), 1);
        saveRecords();
      });
    }
    if (!list.children.length) list.textContent = records.length ? "No matches." : "No calculations yet.";
    $("clear-records").disabled = !records.length || !!query || $("favorites").checked;
  }
  $("history").onclick = () => {
    showHistory();
    $("records").showModal();
    $("search").focus();
  };
  $("search").oninput = $("favorites").onchange = showHistory;
  $("clear-records").onclick = () => {
    if (!confirm("Clear the entire Integral history, including favorites?")) return;
    records = [];
    saveRecords();
  };
  $("copy").onclick = () => {
    const dialog = $("copy-dialog");
    $("copy-tip").hidden = $("copy-value").hidden = true;
    $("copy-options").replaceChildren(...formats.map(([label, value]) => {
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
    canvas = next;
    $("integral-view").hidden = next;
    $("canvas-host").hidden = !next;
    $("integral-mode").setAttribute("aria-pressed", String(!next));
    $("canvas-mode").setAttribute("aria-pressed", String(next));
    $("transfer").textContent = next ? "Open in Integral" : "Open in Canvas";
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
      mode(false);
      replace({fields}, true);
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
      pending = started.transfer;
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
  function shortcuts(e) {
    if (document.querySelector("dialog[open]") || e.target.ownerDocument?.querySelector("dialog[open]")) return;
    const mod = e.ctrlKey || e.metaKey;
    const key = e.code;
    if (key === "F1") (canvas ? frame.contentDocument.getElementById("open-help") : $("help"))?.click();
    else if (!canvas && mod && ["Enter", "NumpadEnter"].includes(key)) $("calculate").click();
    else if (!canvas && mod && e.shiftKey && key === "KeyM") $("more-options").click();
    else if (canvas && mod && key === "KeyN") frame.contentDocument.getElementById("new")?.click();
    else if ((mod || e.altKey) && (key === "Digit1" || key === "Digit2")) mode(key === "Digit2");
    else if (mod && e.shiftKey && key === "KeyO") $("transfer").click();
    else if (mod && (key === "KeyK" || key === "KeyS" || e.shiftKey && ["KeyG", "KeyH"].includes(key))) {
      const ids = canvas ? {KeyG:"focus-graph", KeyH:"open-history", KeyK:"open-keyboard", KeyS:"save-graph"}
        : {KeyG:"expand", KeyH:"history", KeyK:"keyboard", KeyS:"save"};
      (canvas ? frame.contentDocument : document).getElementById(ids[key])?.click();
    } else if (!canvas && key === "Escape" && document.body.classList.contains("graph-only")) $("expand").click();
    else return;
    e.preventDefault();
    e.stopPropagation();
  }
  function connect(api) {
    editor = api;
    previous = get("previous");
    const saved = get("draft");
    if (saved?.fields) editor.apply(saved);
    for (const field of Object.values(api.fields)) field.addEventListener("focusin", () => target = field);
    addEventListener("keydown", shortcuts, true);
    for (const id of ["summary", "steps"]) {
      const bind = () => $(id).contentWindow?.addEventListener("keydown", shortcuts, true);
      $(id).addEventListener("load", bind);
      bind();
    }
    addEventListener("pagehide", persist);
    document.addEventListener("visibilitychange", () => { if (document.hidden) persist(); });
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
