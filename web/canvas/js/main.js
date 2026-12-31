import {Workbook} from "./workbook.js";
import {loadNumerics} from "./numerics.js";
import {answerParts, liveParts, numberOf, titleLatex} from "./answers.js";
import {compile, compileAlone, exactLatex, valueLatex} from "./compile.js";
import {GraphView, stepLabel} from "./graph.js";
import {domainOf} from "./domain.js";
import {ExactPoints} from "./exact.js";
import {formula} from "./formula.js";
import {fromText, nameLatex} from "./from-text.js";
import {History} from "./history.js";
import {isIntegral} from "./integral-entry.js";
import {EXAMPLES, KEYS} from "./keys.js";
import {replaceLimit} from "./limits.js";
import {Layout} from "./layout.js";
import {LineList} from "./list.js";
import {dependents, liveNumber, sliderOf} from "./live.js";
import {AUTO, MethodBar} from "./method-bar.js";
import {numberText} from "./number.js";
import {Reader} from "./reader.js";
import {Sheet} from "./sheet.js";
import {Solver} from "./solver.js";
import {SPEEDS, Sweep} from "./sweep.js";
import {StepsPanel} from "./steps.js";
import {Saver, load} from "./store.js";
import {FloatingWindow} from "./windows.js";

const $ = (id) => document.getElementById(id);

const {MathfieldElement} = window;
MathfieldElement.fontsDirectory = new URL("../../fonts", import.meta.url).href;
MathfieldElement.soundsDirectory = null;

const saved = load();
const layout = new Layout($("app"), $("fold-steps"), saved?.layout, () => saver.later());
const sheet = new Sheet(saved?.sheet);
const graph = new GraphView(document.querySelector("#graph canvas"));
const list = new LineList($("lines"), sheet);
const steps = new StepsPanel($("steps"));
graph.show(saved?.view);
loadNumerics().then(loaded => { if (loaded) graph.resetSamples(); });

// ---- reading the lines ----

const READ_AFTER_MS = 120;
// A message about the line being typed waits until the typing stops.
const COMPLAIN_AFTER_MS = 700;
// Whether sin(30) means 30 degrees. It belongs to all sheets, as on a calculator.
let degrees = saved?.degrees === true;
let results = new Map();
let compiled = compile([]);
let labels = {};
let readTimer = 0;
let reading = false;
const imports = [];
let complainTimer = 0;
// Antiderivatives as functions, by their JavaScript.
const primitives = new Map();

// While a slider or a limit is dragged: the lines that change with it, and the
// numbers of their integrals. The numbers stay until there is an exact answer.
let moving = new Set();
const live = new Map();

// The value of x in the integral of line 3 has the id "3:x"; other ids are numbers.
const ownerOf = (id) => (typeof id === "string" ? Number(id.split(":")[0]) : id);
const letterOf = (id) => (typeof id === "string" ? id.split(":")[1] : null);

const isSolved = (id) => results.get(id)?.kind === "integral";
const message = (id) => results.get(id)?.message || "";
const showMessage = (id) => list.setMessage(id, message(id), results.get(id)?.missing);

function primitive(id) {
  const js = isSolved(id) && !moving.has(id) && solver.state(id)?.result?.antiderivative;
  if (!js) return null;
  if (!primitives.has(js)) primitives.set(js, compileAlone(js));
  return primitives.get(js);
}

function drawCurves() {
  const curves = [];
  for (const {id, color, hidden, hiddenPrimitive, domain} of sheet.lines) {
    const slopes = compiled.slopes.get(id);
    if (slopes && !hidden) curves.push({key: `${id}`, id, color, slopes, domain: domainOf(domain).domain});
    const fn = compiled.curves.get(id);
    const equation = compiled.equations.get(id);
    // As text for Python. During a drag it is out of date.
    const sides = moving.has(id) ? null : results.get(id)?.sides;
    if (equation && !hidden) curves.push({key: `${id}`, id, color, equation, sides});
    if (!fn) continue;
    const shapes = !moving.has(id) && isSolved(id) && solver.state(id)?.result?.shapes;
    if (!hidden) {
      curves.push({
        key: `${id}`, id, color, fn, sides, area: compiled.limits.get(id), shapes: shapes || null});
    }
    // The antiderivative has a switch of its own.
    const dashed = !hiddenPrimitive && primitive(id);
    if (dashed) {
      const form = results.get(id).request.variable === "x"
        && solver.state(id).result.display.replace(/\+ C$/, "").trim();
      curves.push({
        key: `${id}+C`, id, color, fn: dashed, dashed: true, sides: form ? [form] : null});
    }
  }
  graph.signed = isSolved(sheet.selected) && compiled.limits.has(sheet.selected)
    ? `${sheet.selected}` : null;
  graph.setCurves(curves);
  showSweepButton();
}

// ---- the animation of the selected integral ----

const sweep = new Sweep((state) => {
  graph.sweep = state;
  graph.redraw();
  showSweepButton();
});
// The integral that is animated, as [id, limits]: any change ends the animation.
let swept = null;

const canSweep = () => {
  const id = sheet.selected;
  return isSolved(id) && !moving.has(id) && !sheet.line(id).hidden && hasFiniteLimits(id);
};

const idle = [...$("animate").childNodes];

function showSweepButton() {
  const id = sheet.selected;
  const now = `${id} ${compiled.limits.get(id)} ${results.get(id)?.js}`;
  if (sweep.data && (!canSweep() || swept !== now)) {
    sweep.stop();
    return;
  }
  const press = $("animate");
  press.disabled = !canSweep();
  const text = sweep.playing ? "■ Stop" : sweep.data ? "↻ Replay" : "";
  if (press.dataset.text === text) return;
  press.dataset.text = text;
  press.replaceChildren(...(text ? [text] : idle));
}

function playSweep() {
  const id = sheet.selected;
  if (sweep.playing) {
    sweep.stop();
    return;
  }
  const model = solver.state(id)?.result?.model;
  // The solver's number is more exact than the page's own.
  const found = numberOf(model?.result.latex);
  swept = `${id} ${compiled.limits.get(id)} ${results.get(id)?.js}`;
  graph.marked = null;
  const started = sweep.start(compiled.curves.get(id), ...compiled.limits.get(id),
    Number.isFinite(found) ? found : undefined);
  if (!started) say("The animation could not start for this integral.");
  showSweepButton();
}

function showSteps() {
  const {id, latex} = sheet.line(sheet.selected);
  if (moving.has(id)) steps.setStale();
  else if (!latex) steps.showEmpty("Type an integral to see its steps.");
  else if (!isIntegral(latex)) steps.showEmpty("Steps are available for integrals.");
  else if (message(id)) steps.showEmpty(message(id));
  else if (!isSolved(id)) steps.showEmpty("Fill in the integral to see its steps.");
  else {
    steps.show(latex, solver.state(id), labels, {
      comparison: solver.comparison(id), about: methodBar.describe(sheet.line(id).method)});
  }
  methodBar.show(isSolved(id) ? sheet.line(id) : null, hasFiniteLimits(id));
  window.studioChosen?.(!reading && isSolved(id));
}

const hasFiniteLimits = (id) => Boolean(compiled.limits.get(id)?.every(Number.isFinite));

const methodBar = new MethodBar($("method-bar"), {
  onMethod: (choice) => sheet.setMethod(sheet.selected, choice),
  onCompare: (kind) => solver.compare(sheet.selected, kind),
});
steps.onClose = () => solver.closeComparison(sheet.selected);
steps.onCopy = async (text) => {
  try {
    // Integral Studio writes to the clipboard itself; its page has no right to.
    if (window.studioCopy) window.studioCopy(text);
    else await navigator.clipboard.writeText(text);
    say(`Copied: ${text}`);
  } catch {
    say("The answer could not be copied.");
  }
};

// The integrals as they are to be solved now.
function wantIntegrals() {
  solver.want([...results.values()].filter((line) => line.request).map(({id, request}) => {
    const {method, delta, engine} = sheet.line(id);
    const numerical = method && method !== AUTO && methodBar.knows(method) && hasFiniteLimits(id);
    if (numerical) return {id, request: {...request, method, delta: delta || ""}};
    return {id, request: methodBar.has(engine) ? {...request, engine} : request};
  }), sheet.selected);
}

function showAnswer(id) {
  list.setPrimitive(id, Boolean(primitive(id)));
  if (isSolved(id)) {
    if (moving.has(id)) {
      list.setAnswer(id, liveParts(live.get(id) ?? null), true);
      return;
    }
    const state = solver.state(id);
    const finished = ["done", "failed", "cancelled"].includes(state?.status);
    if (finished) live.delete(id);
    list.setAnswer(id, answerParts(state, labels, live.get(id)), !finished);
    return;
  }
  const value = compiled.values.get(id);
  // A line with a derivative also shows what comes out of it.
  const derived = results.get(id)?.derived && `=${results.get(id).derived}`;
  if (value === undefined) list.setAnswer(id, derived ? [{latex: derived}] : []);
  else if (results.get(id)?.plain) list.setAnswer(id, []);
  else if (moving.has(id) && Number.isFinite(value)) {
    list.setAnswer(id, [{number: `= ${numberText(value, 6)}`}], true);
  } else {
    const number = exactLatex(value, reader.exact(results.get(id)?.formula)) ?? valueLatex(value);
    const both = derived && !number.startsWith(derived) && Number.isFinite(value);
    list.setAnswer(id, [...(both ? [{latex: derived}] : []), {latex: number}]);
  }
}

function showSlider(id) {
  const line = results.get(id);
  list.setDomain(id, line?.kind === "slopes");
  if (line?.kind === "integral") {
    list.setConstants(id, Object.fromEntries([...results.keys()]
      .filter((other) => letterOf(other) && ownerOf(other) === id)
      .map((other) => [letterOf(other), compiled.values.get(other)])));
  } else list.setConstants(id, {});
  list.setSlider(id, line?.name, line?.slider ? compiled.values.get(id) : null);
}

// Studio supplies the mode bar and a shared offline cache.
document.body.classList.add("in-app");

const solver = new Solver({
  // ?exact=1000 in the address, for the tests.
  exactMs: Number(new URLSearchParams(location.search).get("exact")) || undefined,
  onUpdate(ids) {
    ids.filter((id) => sheet.line(id) && isSolved(id)).forEach((id) => {
      showAnswer(id);
      if (!moving.has(id)) record(id);
    });
    if (ids.includes(sheet.selected)) showSteps();
    drawCurves();
  },
  onBusy(busy) {
    if (document.body.dataset.engine === "ready") $("status").textContent = busy ? "Calculating..." : "Ready";
    document.body.dataset.busy = String(busy);
  },
  onEngine({desktop, engines}) {
    methodBar.offerEngines(engines);
    document.body.dataset.runs = desktop ? "app" : "browser";
    // The Mac app carries only SymPy and the Rubi rules for the page itself.
    const instead = window.compute.remote;
    if (desktop || instead) {
      $("where").textContent = `${desktop ? "SymPy, the Rubi rules, FriCAS and Giac"
        : "SymPy and the Rubi rules"} run on this computer. Your sheet and calculations stay on it.`;
    }
    if (instead && !desktop) say("The app's engine did not start. SymPy and the Rubi rules are used instead.");
  },
  onLabels(found, methods) {

    labels = found;
    methodBar.offer(methods);
    // A saved method that the engine does not know becomes Auto.
    if (!sheet.dragging) wantIntegrals();
    sheet.lines.forEach(({id}) => showAnswer(id));
    showSteps();
  },
});
const exact = new ExactPoints((...args) => solver.exactPoints(...args), () => graph.redraw());
graph.exactPoints = (...args) => exact.look(...args);
list.onAction = (id, action) => {
  if (action === "cancel") solver.cancel(id);
  else if (action === "retry") solver.retry(id);
  else defineMissing(id);
};

function defineMissing(id) {
  sheet.together(() => {
    for (const name of [...results.get(id).missing].reverse()) {
      if (["x", "y"].includes(name)) sheet.setConstant(id, name, "1");
      else sheet.insert(id, `${nameLatex(name)}=1`);
    }
  });
}

// ---- dragging a slider or a limit ----
//
// Until it is let go, only the page works: the number takes its place in the
// JavaScript of one line. Then the line is read and solved as if it were typed.
let dragged = null;
let frame = 0;

function follow() {
  cancelAnimationFrame(frame);
  frame = 0;
  const previous = compiled;
  compiled = compile([...results.values()]);
  moving = dependents(results, dragged);
  // Preserve sample identities across drag frames. Moving a literal limit
  // changes only the shading. A slider can also change the integrand.
  const limitsOnly = results.get(dragged)?.kind === "integral";
  for (const group of ["curves", "equations"]) {
    for (const [id, fn] of previous[group]) {
      if ((limitsOnly || !moving.has(id)) && compiled[group].has(id)) compiled[group].set(id, fn);
    }
  }
  for (const id of [...moving].filter((item) => !letterOf(item))) {
    if (isSolved(id)) live.set(id, liveNumber(compiled, id));
    showAnswer(id);
    showSlider(id);
  }
  if (moving.has(sheet.selected)) steps.setStale();
  drawCurves();
}

function move(id, change, apply) {
  dragged = id;
  results.set(id, {...results.get(id), ...change});
  apply();
  // A mouse can report more often than the screen is drawn.
  frame ||= requestAnimationFrame(follow);
}

function moveSlider(id, text) {
  if (!results.get(id)?.slider) return;
  const {latex} = sheet.line(ownerOf(id));
  move(id, {js: `(${text})`}, letterOf(id)
    ? () => sheet.dragConstant(ownerOf(id), letterOf(id), text)
    : () => sheet.drag(id, `${latex.slice(0, latex.indexOf("=") + 1)}${text}`));
}

function moveLimit(id, index, text) {
  const limits = results.get(id)?.limits;
  if (!limits) return;
  const slider = sliderOf(results, limits[index]);
  if (slider !== undefined) {
    moveSlider(slider, text);
    return;
  }
  const changed = limits.map((js, i) => (i === index ? `(${text})` : js));
  move(id, {limits: changed}, () =>
    sheet.drag(id, replaceLimit(sheet.line(id).latex, index, text)));
}

list.onSlide = moveSlider;
graph.onLimit = moveLimit;
graph.onDrop = () => sheet.drop();

function showResults(found) {
  // Read before the drag began. The sheet is read again when it ends.
  if (sheet.dragging || readTimer) return;
  reading = false;
  window.sheetIsRead = true;
  moving = new Set();
  // Lines removed meanwhile are gone from the list as well.
  results = new Map(found.filter(({id}) => sheet.line(ownerOf(id))).map((line) => [line.id, line]));
  compiled = compile([...results.values()]);
  wantIntegrals();
  for (const [id, {kind}] of results) {
    if (letterOf(id)) continue;
    showAnswer(id);
    showSlider(id);
    list.setGraphed(id, kind !== "value");
    // The line that is being typed is left in peace until the typing stops.
    if (id !== sheet.selected || !complainTimer) showMessage(id);
  }
  reader.want([...results.values()].map(({formula}) => formula).filter(Boolean));
  showSteps();
  drawCurves();
  while (!reading && imports.length) window.openIntegral(imports.shift());
}

let readerIsReady;
// In the browser, one Python after the other: together they would both start late.
solver.begin(new Promise((resolve) => { readerIsReady = resolve; }));
const reader = new Reader({
  onStatus(text, state) {
    $("status").textContent = text;
    document.body.dataset.engine = state;
    window.dispatchEvent(new CustomEvent("engine-state", {detail: {state, text}}));
    if (state === "ready") readerIsReady();
  },
  onResults: showResults,
  onExact(formula) {
    // What is being typed or dragged is read again, and shown then.
    if (reading || sheet.dragging) return;
    for (const [id, line] of results) if (line.formula === formula && sheet.line(id)) showAnswer(id);
  },
});

function readSoon(delay = READ_AFTER_MS) {
  clearTimeout(readTimer);
  reading = true;
  window.studioChosen?.(false);
  readTimer = setTimeout(() => {
    readTimer = 0;
    reader.read(list.texts().map((line) => ({...line, degrees})));
  }, delay);
  clearTimeout(complainTimer);
  complainTimer = setTimeout(() => {
    complainTimer = 0;
    if (sheet.line(sheet.selected)) showMessage(sheet.selected);
  }, COMPLAIN_AFTER_MS);
}

const TIP = $("tip").textContent;
const NOT_SAVED = "Your lines cannot be saved: this browser's storage is full or switched off.";
let tipTimer = 0;
// A message in the status bar, for a few seconds.
function say(text) {
  $("tip").textContent = text;
  clearTimeout(tipTimer);
  tipTimer = setTimeout(() => { $("tip").textContent = TIP; }, 6000);
}
const book = new Workbook(saved, sheet, graph, list, () => saver.later());
const saver = new Saver(() => ({...book.contents(), layout, degrees}), (worked) => {
  if (!worked) $("tip").textContent = NOT_SAVED;
  else if ($("tip").textContent === NOT_SAVED) $("tip").textContent = TIP;
});
graph.onView = () => saver.later();
addEventListener("pagehide", () => saver.now());
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") saver.now();
});

sheet.subscribe(({type, id, changed}) => {
  saver.later();
  $("undo").disabled = !sheet.canUndo;
  $("redo").disabled = !sheet.canRedo;
  if (type === "move") {
    drawCurves();
    readSoon(0);
    return;
  }
  if (type === "toggle") {
    drawCurves();
    return;
  }
  if (type === "drag") return;
  if (type === "drop") {
    if (frame) follow();
    readSoon(0);
    return;
  }
  if (type === "method") {
    wantIntegrals();
    showAnswer(id);
    showSteps();
    drawCurves();
    return;
  }
  if (type === "domain") {
    showSlider(id);
    drawCurves();
    return;
  }
  if (type === "range") {
    showSlider(id);
    return;
  }
  if (type === "clear") {
    live.clear();
    moving = new Set();
    compiled = compile([]);
    results = new Map();
    wantIntegrals();
    drawCurves();
  }
  if (["edit", "undo"].includes(type)) {
    live.clear();
    for (const line of changed ?? [id]) {
      list.setMessage(line, "");
      list.setStale(line);
    }
  }
  if (type === "select") {
    solver.select(id);
    for (const line of sheet.lines) {
      if (line.id !== id) showMessage(line.id);
    }
    showSteps();
    drawCurves();
    return;
  }
  // An edited integral keeps its old steps until it has been read again.
  if (!["edit", "undo"].includes(type) || !isSolved(id) || !isIntegral(sheet.line(id).latex)) showSteps();
  readSoon();
});
showSteps();

if (sheet.isEmpty) window.sheetIsRead = true;
else readSoon(0);

const undo = (again) => {
  list.settle();
  if (again) sheet.redo();
  else sheet.undo();
};
$("undo").addEventListener("click", () => undo(false));
$("redo").addEventListener("click", () => undo(true));
// Before MathLive sees the keys: it would undo in one field only, whatever was done last.
document.addEventListener("keydown", (event) => {
  if (!(event.metaKey || event.ctrlKey) || event.altKey || event.key.toLowerCase() !== "z") return;
  // A text box, such as the end of a slider, has its own.
  if (event.target.matches?.('input[type="text"]') || question.open) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  undo(event.shiftKey);
}, {capture: true});
const question = $("new-question");
const startNew = () => {
  sheet.clear();
  graph.marked = null;
  graph.home();
};
$("new").addEventListener("click", () => (sheet.isEmpty ? startNew() : question.showModal()));
question.addEventListener("close", () => {
  if (question.returnValue === "new") startNew();
  else list.focus(sheet.selected);
  question.returnValue = "";
});
$("insert-integral").addEventListener("click", () => {
  // An integral has a line of its own.
  if (sheet.line(sheet.selected).latex) sheet.add(sheet.selected);
  list.insertIntegral();
});
for (const key of document.querySelectorAll("[data-math]")) {
  key.addEventListener("click", () => list.insert(key.dataset.math));
}
$("zoom-in").addEventListener("click", () => graph.zoomIn());
$("zoom-out").addEventListener("click", () => graph.zoomOut());
$("home").addEventListener("click", () => graph.home());
$("fit").addEventListener("click", () => graph.fit(sheet.selected));
$("back").addEventListener("click", () => graph.travel(-1));
$("forward").addEventListener("click", () => graph.travel(1));
const setBox = (on) => {
  graph.boxZoom = on;
  $("box").setAttribute("aria-pressed", String(on));
  graph.canvas.classList.toggle("box", on);
};
$("box").addEventListener("click", () => setBox(!graph.boxZoom));
graph.onBox = () => setBox(false);
$("save-graph").addEventListener("click", () => {
  graph.canvas.toBlob((blob) => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "Integral graph.png";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
  });
});
$("animate").addEventListener("click", playSweep);

// ---- the windows ----

const windows = Object.fromEntries(["keyboard", "history", "examples", "help"].map((name) => {
  const item = new FloatingWindow($(name));
  $(`open-${name}`).addEventListener("click", () => item.toggle());
  return [name, item];
}));

// Puts lines at the end of the sheet; the last one is selected.
function addLines(lines, choice = {}) {
  if (document.body.classList.contains("graph-only")) focusView(false);
  list.settle();
  sheet.together(() => {
    const empty = sheet.lines.at(-1);
    let last = empty;
    for (const latex of lines) last = sheet.insert(last.id, latex);
    if (choice.method || choice.engine) sheet.setMethod(last.id, choice);
    if (choice.domain) sheet.setDomain(last.id, choice.domain);
    for (const [letter, value] of Object.entries(choice.constants ?? {})) {
      sheet.setConstant(last.id, letter, value);
    }
    sheet.select(last.id);
    if (!empty.latex) sheet.remove(empty.id);
  });
}

function row(latex, note, action) {
  const press = document.createElement("button");
  press.type = "button";
  press.append(formula(latex));
  if (note) press.append(Object.assign(document.createElement("small"), {textContent: note}));
  press.addEventListener("click", action);
  return press;
}

$("examples").querySelector(".rows").append(...EXAMPLES.map(({lines, note, ...choice}) =>
  row(lines.join(",\\quad "), note ?? choice.method, () => {
    meanAngles(false, lines);
    addLines(lines, choice);
  })));

// Angles in radians or degrees, for every line.
const showAngle = () => {
  $("angle").textContent = degrees ? "DEG" : "RAD";
  $("angle").setAttribute("aria-label", `Angles in ${degrees ? "degrees" : "radians"}`);
  $("angle").title = `Angles are in ${degrees ? "degrees: sin(30) = 1/2" : "radians: sin(π/6) = 1/2"}. `
    + `Click for ${degrees ? "radians" : "degrees"}.`;
};
function setDegrees(on) {
  degrees = on;
  showAngle();
  saver.later();
  readSoon(0);
}
$("angle").addEventListener("click", () => setDegrees(!degrees));
showAngle();
// What comes from elsewhere keeps its meaning: the examples and the calculator use radians.
function meanAngles(inDegrees, texts) {
  if (degrees === inDegrees || !texts.some((text) => /(sin|cos|tan|sec|csc|cot)(?!h)/.test(text ?? ""))) return;
  setDegrees(inDegrees);
  say(`Angles are in ${inDegrees ? "degrees" : "radians"} now, as in this formula.`);
}

const focusGraph = $("focus-graph");
function focusView(on) {
  document.body.classList.toggle("graph-only", on);
  focusGraph.setAttribute("aria-pressed", String(on));
  focusGraph.textContent = on ? "Restore columns" : "Graph only";
  if (!on) list.focus(sheet.selected);
}
focusGraph.addEventListener("click", () => focusView(!document.body.classList.contains("graph-only")));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && document.body.classList.contains("graph-only")
      && !event.target.closest("dialog") && !question.open) focusView(false);
});

const history = new History();
function updateHistory(change) {
  withHistoryLock("canvas-history", () => {
    history.refresh();
    change();
    if (windows.history.isOpen) showHistory();
  });
}
addEventListener("storage", event => {
  if (!event.key || event.key === "integral-studio:canvas-history") {
    history.refresh();
    if (windows.history.isOpen) showHistory();
  }
});
let cleared = [];
let forget;
$("search-history").addEventListener("input", showHistory);
function showHistory() {
  const query = $("search-history").value.trim().toLowerCase();
  const rows = history.entries.filter(({shown, latex, note}) =>
    [shown, latex, note].join(" ").toLowerCase().includes(query));
  $("history").querySelector(".rows").replaceChildren(...rows.map((entry) =>
    row(entry.shown, [entry.time && new Date(entry.time).toLocaleString(), entry.note].filter(Boolean).join(" · "),
      () => {
        meanAngles(entry.degrees === true, [entry.latex]);
        addLines([entry.latex], entry);
      })));
  $("clear-history").disabled = !history.entries.length || !!query;
}
$("open-history").addEventListener("click", () => {
  history.refresh();
  showHistory();
  if (windows.history.isOpen) $("search-history").focus();
});
function forgetCleared() {
  cleared = [];
  $("undo-clear").hidden = true;
  clearTimeout(forget);
}
$("clear-history").addEventListener("click", () => updateHistory(() => {
  cleared = history.entries.concat(cleared);
  history.clear();
  $("undo-clear").hidden = false;
  clearTimeout(forget);
  forget = setTimeout(forgetCleared, 15000);
}));
$("undo-clear").addEventListener("click", () => updateHistory(() => {
  history.restore(cleared);
  forgetCleared();
}));

// Notes a solved integral. What other lines define is written out, so that it can be
// solved again without them. Noted when it is shown, and once more when FriCAS has completed
// it: history.add() replaces the first entry.
function record(id) {
  const state = solver.state(id);
  const version = state?.fricas?.fills ? "filled" : "shown";
  if (state?.status !== "done" || state.recorded === version) return;
  state.recorded = version;
  const line = results.get(id);
  const {function: body, lower, upper, variable} = line.request;
  const box = "\\placeholder{}";
  const latex = line.uses.length
    ? `\\int_{${lower ? fromText(lower) : box}}^{${upper ? fromText(upper) : box}}${fromText(body)}\\,d${variable}`
    : sheet.line(id).latex;
  const {method, delta, engine} = sheet.line(id);
  const divergent = state.result.model.result.text_key === "divergent";
  const numerical = method && method !== AUTO ? {method, delta} : {engine};
  // With other lines filled in, the factor pi/180 stands in the formula itself.
  const inDegrees = degrees && !line.uses.length && line.angles;
  const entry = {time: Date.now(),
    latex, shown: titleLatex(latex, state), ...numerical, ...(inDegrees && {degrees: true}),
    note: [divergent && "Divergent", inDegrees && "Degrees", numerical.method, numerical.engine].filter(Boolean).join(" · ")};
  updateHistory(() => history.add(entry));
}

// The math keyboard, one page of keys at a time.
const pages = Object.keys(KEYS);
function showKeys(page) {
  $("keyboard").querySelector(".tabs").replaceChildren(...pages.map((name) => {
    const tab = Object.assign(document.createElement("button"), {
      type: "button", className: "button", textContent: name});
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", String(name === page));
    tab.addEventListener("click", () => showKeys(name));
    return tab;
  }));
  $("keyboard").querySelector(".keys").replaceChildren(...KEYS[page].map(([label, latex, title, kind]) => {
    const key = Object.assign(document.createElement("button"), {
      type: "button", className: "button", textContent: label, title});
    key.addEventListener("click", () => (kind ? list.command(latex) : list.insert(latex)));
    return key;
  }));
}
showKeys(pages[0]);
const showSpeed = () => {
  sweep.speed = SPEEDS[$("speed").value];
  $("speed-text").textContent = `${sweep.speed}×`;
};
$("speed").max = SPEEDS.length - 1;
$("speed").value = SPEEDS.indexOf(1);
$("speed").addEventListener("input", showSpeed);
showSpeed();
graph.onHover = (x) => sweep.follow(x);

// The point under the pointer, with the digits one pixel is worth.
const canvas = graph.canvas;
canvas.addEventListener("pointermove", (event) => {
  const box = canvas.getBoundingClientRect();
  const {x, y} = graph.toGraph(event.clientX - box.left, event.clientY - box.top);
  const {scale, stretch} = graph.view;
  const label = (value, size) => stepLabel(value, 10 ** Math.floor(Math.log10(1 / size)));
  $("pointer").textContent = `x = ${label(x, scale)}, y = ${label(y, scale * stretch)}`;
});
canvas.addEventListener("pointerleave", () => {
  $("pointer").textContent = "";
  sweep.end();
});

// ---- for a program that shows this page beside another calculator ----

// An integral as the fields of the calculator want it. The engine's text of a slider at
// 1 is sin(1*x); the 1 is left out where nothing before it belongs to it.
const FACTOR_ONE = /(^|[+(*,]|(?<!\^)-)\s*1\*(?=[A-Za-z(])/g;
const written = (text) => fromText(text.replace(FACTOR_ONE, "$1"));
window.integralFields = ({function: body, variable, lower, upper, values = {}}) => ({
  function: written(body), variable: nameLatex(variable),
  lower: lower ? written(lower) : "",
  upper: upper ? written(upper) : "",
  parameters: Object.entries(values).map(([name, value]) => `${nameLatex(name)}=${value}`).join(","),
});
// The selected integral with its sliders as letters and their values, or without any.
window.adjustableIntegral = () => results.get(sheet.selected).adjustable ?? window.chosenIntegral();
// How it is solved: {method, engine, delta}, for the calculator.
window.chosenWay = () => {
  const {method, engine, delta} = sheet.line(sheet.selected);
  return {method: method || AUTO, engine: engine || "auto", delta: delta || ""};
};
// The selected integral with what other lines define filled in, as the engine reads
// it: {function, lower, upper, variable}. Null when no integral is selected.
window.chosenIntegral = () => (!reading && isSolved(sheet.selected) ? results.get(sheet.selected).request : null);

// Puts an integral on the sheet, or selects it if it is there. The texts are as the engine
// writes them.
// values: numbers for the letters in it; they get sliders. `filled` is the function
// with these numbers, for letters that have another value here.
window.openIntegral = (request) => {
  // Re-entering the iframe can restore focus to the previous MathLive field.
  // Do that before selecting the imported line, while the old selection is valid.
  list.guardPreviousFocus();
  $("add-line").focus({preventScroll: true});
  // Undo and edits change the lines before the reader has updated their names.
  list.settle();
  if (reading) {
    imports.push(request);
    return;
  }
  let {function: body, filled, lower, upper, resolvedLimits, variable, values} = request;
  meanAngles(false, [body, filled, lower, upper, ...Object.values(values)]);
  const {method = "", engine = "", delta = ""} = request;
  const way = {method: method === AUTO ? "" : method, engine: engine === "auto" ? "" : engine, delta};
  if (document.body.classList.contains("graph-only")) focusView(false);
  const box = "\\placeholder{}";
  const integral = (inside) =>
    `\\int_{${lower ? fromText(lower) : box}}^{${upper ? fromText(upper) : box}}${fromText(inside)}\\,d${nameLatex(variable)}`;
  const names = Object.keys(values).filter((name) => !["x", "y"].includes(name));
  const line = (name) => `${nameLatex(name)}=${fromText(values[name])}`;
  // x·sin(x) and x sin(x) are the same.
  const plain = (latex) => latex.replace(/\\(cdot|left|right|,)|[\s{}]/g, "");
  const find = (latex) => sheet.lines.find((item) => plain(item.latex) === plain(latex));
  const missing = names.filter((name) => !find(line(name)));
  const taken = new Set([...results.values()].map(({name}) => name));
  const constants = Object.fromEntries(Object.entries(values)
    .filter(([name, value]) => ["x", "y"].includes(name) && Number.isFinite(Number(value))));
  const clash = missing.some((name) => taken.has(name) || sheet.lines.some(
    (item) => plain(item.latex).startsWith(plain(nameLatex(name)) + "=")))
    || Object.keys(values).length > names.length + Object.keys(constants).length;
  if (clash && resolvedLimits) {
    [lower, upper] = resolvedLimits;
    say("Parameter already used. Inserted the integral with its original values.");
  }
  const wanted = integral(clash ? filled : body);
  const there = !Object.keys(constants).length && find(wanted);
  if (there && (clash || !missing.length)) {
    sheet.select(there.id);
    // Solved in the same way as where it comes from.
    const now = [there.method, there.engine, there.delta].map((value) => value || "");
    if (String(now) !== String([way.method, way.engine, way.delta])) sheet.setMethod(there.id, way);
  } else if (clash) addLines([wanted], way);
  else addLines([...missing.map(line), wanted], {constants, ...way});
  list.focus(sheet.selected);
};

// Where the graph has no room for its legend, it stands below.
const legend = $("legend");
graph.onLegend = (lines) => {
  const shown = JSON.stringify(lines);
  if (legend.dataset.shown === shown) return;
  legend.dataset.shown = shown;
  legend.hidden = !lines.length;
  legend.replaceChildren(...lines.map(({ink, text}) => {
    const part = Object.assign(document.createElement("span"), {textContent: text});
    part.style.setProperty("--ink", ink);
    return part;
  }));
};
graph.redraw();

// For the tests.
Object.assign(window, {sheet, graph, solver, saver, sweep});

document.body.dataset.ready = "true";
