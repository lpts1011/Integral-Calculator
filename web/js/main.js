import {answerParts} from "./answers.js";
import {compile, compileAlone, valueLatex} from "./compile.js";
import {initDividers} from "./dividers.js";
import {GraphView, stepLabel} from "./graph.js";
import {isIntegral} from "./integral-entry.js";
import {LineList} from "./list.js";
import {Reader} from "./reader.js";
import {Sheet} from "./sheet.js";
import {Solver} from "./solver.js";
import {StepsPanel} from "./steps.js";

const $ = (id) => document.getElementById(id);

const {MathfieldElement} = window;
MathfieldElement.fontsDirectory = new URL("../vendor/fonts", import.meta.url).href;
MathfieldElement.soundsDirectory = null;

initDividers($("app"));
const sheet = new Sheet();
const graph = new GraphView(document.querySelector("#graph canvas"));
const list = new LineList($("lines"), sheet);
const steps = new StepsPanel($("steps"));

// ---- reading the lines ----

const READ_AFTER_MS = 120;
// A message about the line being typed waits until the typing stops.
const COMPLAIN_AFTER_MS = 700;
let results = new Map();
let compiled = {curves: new Map(), values: new Map(), limits: new Map()};
let labels = {};
let readTimer = 0;
let complainTimer = 0;
// Antiderivatives as functions, by their JavaScript.
const primitives = new Map();

const isSolved = (id) => results.get(id)?.kind === "integral";
const message = (id) => results.get(id)?.message || "";

function primitive(id) {
  const js = isSolved(id) && solver.state(id)?.result?.antiderivative;
  if (!js) return null;
  if (!primitives.has(js)) primitives.set(js, compileAlone(js));
  return primitives.get(js);
}

function drawCurves() {
  const curves = [];
  for (const {id, color, hidden} of sheet.lines) {
    const fn = compiled.curves.get(id);
    if (hidden || !fn) continue;
    curves.push({color, fn, area: compiled.limits.get(id)});
    const dashed = primitive(id);
    if (dashed) curves.push({color, fn: dashed, dashed: true});
  }
  graph.setCurves(curves);
}

function showSteps() {
  const {id, latex} = sheet.line(sheet.selected);
  if (!latex) steps.showEmpty("Type an integral to see its steps.");
  else if (!isIntegral(latex)) steps.showEmpty("Steps are available for integrals.");
  else if (message(id)) steps.showEmpty(message(id));
  else if (!isSolved(id)) steps.showEmpty("Fill in the integral to see its steps.");
  else steps.show(latex, solver.state(id), labels);
}

function showAnswer(id) {
  if (isSolved(id)) {
    list.setAnswer(id, answerParts(solver.state(id), labels));
    return;
  }
  const value = compiled.values.get(id);
  list.setAnswer(id, value === undefined || results.get(id)?.plain ? [] : [{latex: valueLatex(value)}]);
}

const solver = new Solver({
  // ?exact=1000 in the address, for the tests.
  exactMs: Number(new URLSearchParams(location.search).get("exact")) || undefined,
  onUpdate(ids) {
    ids.filter((id) => sheet.line(id) && isSolved(id)).forEach(showAnswer);
    if (ids.includes(sheet.selected)) showSteps();
    drawCurves();
  },
  onBusy(busy) {
    if (document.body.dataset.engine === "ready") $("status").textContent = busy ? "Calculating..." : "Ready";
    document.body.dataset.busy = String(busy);
  },
  onLabels(found) {
    labels = found;
    sheet.lines.forEach(({id}) => showAnswer(id));
    showSteps();
  },
});
list.onAction = (id, action) => (action === "cancel" ? solver.cancel(id) : solver.retry(id));

function showResults(found) {
  // Lines removed meanwhile are gone from the list as well.
  results = new Map(found.filter(({id}) => sheet.line(id)).map((line) => [line.id, line]));
  compiled = compile([...results.values()]);
  solver.want(
    [...results.values()].filter((line) => line.request).map(({id, request}) => ({id, request})),
    sheet.selected);
  for (const [id, {kind}] of results) {
    showAnswer(id);
    list.setGraphed(id, kind !== "value");
    if (id !== sheet.selected) list.setMessage(id, message(id));
  }
  showSteps();
  drawCurves();
}

const reader = new Reader({
  onStatus(text, state) {
    $("status").textContent = text;
    document.body.dataset.engine = state;
    // One Python after the other: together they would both start late.
    if (state === "ready") solver.begin();
  },
  onResults: showResults,
});

function readSoon() {
  clearTimeout(readTimer);
  readTimer = setTimeout(() => reader.read(list.texts()), READ_AFTER_MS);
  clearTimeout(complainTimer);
  complainTimer = setTimeout(() => {
    if (sheet.line(sheet.selected)) list.setMessage(sheet.selected, message(sheet.selected));
  }, COMPLAIN_AFTER_MS);
}

sheet.subscribe(({type, id}) => {
  $("undo").disabled = !sheet.canUndo;
  if (type === "toggle") {
    drawCurves();
    return;
  }
  if (type === "edit") {
    list.setMessage(id, "");
    list.setStale(id);
  }
  if (type === "select") {
    solver.select(id);
    for (const line of sheet.lines) {
      if (line.id !== id) list.setMessage(line.id, message(line.id));
    }
    showSteps();
    return;
  }
  // An edited integral keeps its old steps until it has been read again.
  if (type !== "edit" || !isSolved(id) || !isIntegral(sheet.line(id).latex)) showSteps();
  readSoon();
});
showSteps();

$("undo").addEventListener("click", () => sheet.undo());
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

// The point under the pointer, with the digits one pixel is worth.
const canvas = graph.canvas;
canvas.addEventListener("pointermove", (event) => {
  const box = canvas.getBoundingClientRect();
  const {x, y} = graph.toGraph(event.clientX - box.left, event.clientY - box.top);
  const step = 10 ** Math.floor(Math.log10(1 / graph.view.scale));
  $("pointer").textContent = `x = ${stepLabel(x, step)}, y = ${stepLabel(y, step)}`;
});
canvas.addEventListener("pointerleave", () => { $("pointer").textContent = ""; });

// For the tests.
Object.assign(window, {sheet, graph, solver});

document.body.dataset.ready = "true";
