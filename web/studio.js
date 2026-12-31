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

  let records = [];
  let memoryOnly = false;
  function refreshRecords() {
    if (memoryOnly) return;
    const saved = get("history");
    records = Array.isArray(saved) ? saved.filter(r => r?.fields && Number.isFinite(r.time)) : [];
  }
  function sameRecord(a, b) {
    return a.label === b.label && a.method === b.method && a.engine === b.engine && a.delta === b.delta;
  }
  // Serialize read-modify-write across tabs. Apply just the requested change
  // to the latest list, including when a confirmation prompt was left open.
  function editHistory(change) {
    function commit() {
      refreshRecords();
      change();
      if (!put("history", records)) memoryOnly = true;
      if ($("records").open) showHistory();
    }
    withHistoryLock("history", commit);
  }
  function refreshOpenHistory() {
    refreshRecords();
    if ($("records").open) showHistory();
  }
  addEventListener("storage", event => {
    if (!event.key || event.key === prefix + "history") refreshOpenHistory();
  });
  addEventListener("pageshow", refreshOpenHistory);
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
    if (!answer) return;
    const entry = {...input, time: Date.now(), answer};
    editHistory(() => {
      const at = records.findIndex(r => sameRecord(r, entry));
      const favorite = at >= 0 && records.splice(at, 1)[0].favorite;
      records.unshift({...entry, favorite});
      if (records.length > 200) records.splice(records.findLastIndex(r => !r.favorite), 1);
    });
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
        const favorite = !item.favorite;
        editHistory(() => {
          const current = records.find(r => sameRecord(r, item));
          if (current) current.favorite = favorite;
        });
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
        editHistory(() => {
          records = records.filter(r => !sameRecord(r, item) || r.time !== item.time);
        });
      });
    }
    if (!list.children.length) list.textContent = records.length ? "No matches." : "No calculations yet.";
    $("clear-records").disabled = !records.length || !!query || $("favorites").checked;
  }
  $("history").onclick = () => {
    refreshRecords();
    showHistory();
    $("records").showModal();
    $("search").focus();
  };
  $("search").oninput = $("favorites").onchange = showHistory;
  $("clear-records").onclick = () => {
    if (!confirm("Clear the entire Integral history, including favorites?")) return;
    editHistory(() => { records = []; });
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

  // Keep the split view mounted, including its scroll position and chosen method.
  const reader = $("steps-reader"), dialog = $("steps-dialog");
  const workspace = frame => frame.contentWindow.resultWorkspace;
  function updateSteps() {
    const data = workspace($("steps"))?.snapshot();
    const model = data?.model;
    const available = model?.methods?.some(m => m.steps?.length) || model?.steps?.length;
    $("show-steps").disabled = document.body.dataset.busy === "true" ||
      !available ||
      $("steps").contentDocument.body.classList.contains("stale");
  }
  function showReader() {
    if (!dialog.open || !workspace(reader)) return;
    workspace(reader).setData(structuredClone(workspace($("steps")).snapshot()));
    reader.contentDocument.getElementById("steps-label").hidden = true;
    reader.contentWindow.scrollTo(0, 0);
    $("copy-steps").disabled = false;
  }
  reader.onload = () => {
    reader.contentWindow.addEventListener("keydown", e => {
      if (e.key === "Escape") dialog.close();
    });
    reader.contentDocument.addEventListener("click", () => {
      $("copy-steps").textContent = "Copy steps";
      $("steps-manual").hidden = true;
    });
    showReader();
  };
  $("show-steps").onclick = () => {
    dialog.showModal();
    if (!reader.src) reader.src = "results.html";
    else showReader();
  };
  dialog.onclose = () => {
    $("steps-manual").hidden = true;
    $("copy-steps").disabled = true;
    $("copy-steps").textContent = "Copy steps";
  };
  $("maximize-steps").onclick = e => {
    const full = dialog.classList.toggle("maximized");
    e.currentTarget.textContent = full ? "Restore" : "Maximize";
    e.currentTarget.setAttribute("aria-pressed", String(full));
  };
  $("copy-steps").onclick = async () => {
    const {model, labels} = workspace(reader).snapshot();
    const method = model.methods?.[model.method_index || 0];
    const steps = method?.steps || model.steps;
    const text = [executed, method?.label, ...steps.map((step, i) => [
      (i + 1) + ". " + (labels[step.key] || step.key),
      step.latex || labels[step.text_key] || step.text,
      step.why, step.detail, labels[step.note_key], labels[step.detail_key],
    ].filter(Boolean).join("\n"))].filter(Boolean).join("\n\n");
    try {
      await navigator.clipboard.writeText(text);
      $("copy-steps").textContent = "Copied";
      setTimeout(() => $("copy-steps").textContent = "Copy steps", 1600);
    } catch {
      $("steps-manual").hidden = false;
      const field = $("steps-manual").querySelector("textarea");
      field.value = text;
      field.focus();
      field.select();
    }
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
    if (!next) editor.startIntegral();
    canvas = next;
    $("integral-view").hidden = next;
    $("canvas-host").hidden = !next;
    $("integral-mode").setAttribute("aria-pressed", String(!next));
    $("canvas-mode").setAttribute("aria-pressed", String(next));
    $("transfer").textContent = next ? "Open in Integral" : "Open in Canvas";
    $("copy").hidden = $("show-steps").hidden = next;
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
      replace({fields, shown: true}, true);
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
  const bar = $("menubar"), popup = $("commands");
  const tabs = [...bar.querySelectorAll("button")];
  const modifier = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl+";
  let opened = null;

  function commands() {
    return [
      [["Integral", "integral-mode", "1"], ["Canvas", "canvas-mode", "2"],
        [$("transfer").textContent, "transfer", "Shift+O"]],
      canvas ? [["New Sheet", "add-sheet", "N"], ["Rename Sheet…", "rename-sheet"],
        ["Delete Sheet…", "delete-sheet"], ["Clear Current Sheet…", "new"], ["Save Graph…", "save-graph", "S"]]
        : [["Calculate", "calculate", "Enter"], ["Reset", "reset"], ["Save…", "save", "S"], ["Copy Result…", "copy"]],
      [["Toggle Graph Only", canvas ? "focus-graph" : "expand", "Shift+G"],
        [canvas ? "Show or Hide Steps" : "Show Steps", canvas ? "fold-steps" : "show-steps"],
        ["History", canvas ? "open-history" : "history", "Shift+H"],
        ["Math Keyboard", canvas ? "open-keyboard" : "keyboard", "K"],
        ...(canvas ? [] : [["More Options", "more-options", "Shift+M"]])],
      [["Examples", canvas ? "open-examples" : "examples"], [canvas ? "Canvas Help" : "Integral Help", canvas ? "open-help" : "help", "F1"]],
    ];
  }
  function control(id) {
    return $(id) || (canvas && frame.contentDocument?.getElementById(id));
  }
  function closeMenu() {
    if (!opened) return;
    opened.setAttribute("aria-expanded", "false");
    opened = null;
    popup.hidden = true;
    popup.replaceChildren();
  }
  function openMenu(tab) {
    closeMenu();
    opened = tab;
    tab.setAttribute("aria-expanded", "true");
    popup.setAttribute("aria-label", tab.textContent);
    for (const [label, id, shortcut] of commands()[tabs.indexOf(tab)]) {
      const item = document.createElement("button");
      item.setAttribute("role", "menuitem");
      item.textContent = label;
      const target = control(id);
      item.disabled = !target || target.disabled;
      if (shortcut) {
        const hint = document.createElement("span");
        hint.textContent = shortcut === "F1" ? shortcut : modifier + shortcut;
        item.append(hint);
      }
      item.onclick = () => {
        closeMenu();
        if (id === "examples") {
          target.focus();
          try { target.showPicker?.(); } catch { /* Keyboard selection still works. */ }
        } else target.click();
      };
      popup.append(item);
    }
    popup.hidden = false;
    positionMenu();
    popup.querySelector(":enabled")?.focus();
  }
  function positionMenu() {
    if (!opened) return;
    const rightmost = bar.clientWidth - popup.getBoundingClientRect().width - 4;
    popup.style.left = Math.max(0, Math.min(opened.offsetLeft, rightmost)) + "px";
  }
  addEventListener("resize", positionMenu);
  for (const tab of tabs) {
    tab.setAttribute("aria-haspopup", "menu");
    tab.setAttribute("aria-expanded", "false");
    tab.onclick = () => opened === tab ? closeMenu() : openMenu(tab);
    tab.setAttribute("aria-controls", "commands");
  }
  addEventListener("pointerdown", e => { if (!bar.contains(e.target)) closeMenu(); });
  addEventListener("blur", closeMenu);
  function shortcuts(e) {
    if (document.querySelector("dialog[open]") || e.target.ownerDocument?.querySelector("dialog[open]")) return;
    const mod = e.ctrlKey || e.metaKey;
    const key = e.code;
    if (key === "F10" && !e.shiftKey) openMenu(tabs[0]);
    else if (key === "ArrowDown" && tabs.includes(e.target)) openMenu(e.target);
    else if (opened && key === "Escape") {
      opened.focus();
      closeMenu();
    } else if (opened && ["ArrowLeft", "ArrowRight"].includes(key)) {
      openMenu(tabs[(tabs.indexOf(opened) + (key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length]);
    } else if (opened && ["ArrowUp", "ArrowDown"].includes(key)) {
      const rows = [...popup.querySelectorAll(":enabled")];
      rows[(rows.indexOf(document.activeElement) + (key === "ArrowDown" ? 1 : -1) + rows.length) % rows.length]?.focus();
    } else {
      if (key === "Tab") closeMenu();
      if (!canvas && key === "Escape" && document.body.classList.contains("graph-only")) $("expand").click();
      else {
        const letter = key === "NumpadEnter" ? "Enter" : key.replace(/^(Key|Digit)/, "");
        const shortcut = key === "F1" ? key : mod ? (e.shiftKey ? "Shift+" : "") + letter
          : e.altKey && ["Digit1", "Digit2"].includes(key) ? letter : null;
        if (!shortcut) return;
        const action = commands().flat().find(row => row[2] === shortcut);
        if (!action) return;
        closeMenu();
        control(action[1])?.click();
      }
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
  return {connect, snapshot, backup, result, label, notice, get, put, updateSteps,
    canvasBusy() { return frame.contentDocument?.body?.dataset.busy === "true"; },
    stale(value) { $("copy").disabled = !answer || value; },
    clear() { $("show-steps").disabled = true; answer = ""; $("copy").disabled = true; },
  };
})();
