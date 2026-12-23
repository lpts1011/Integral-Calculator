import {compile, valueLatex} from "./compile.js";
import {initDividers} from "./dividers.js";
import {GraphView, stepLabel} from "./graph.js";
import {isIntegral} from "./integral-entry.js";
import {LineList} from "./list.js";
import {Reader} from "./reader.js";
import {Sheet} from "./sheet.js";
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

function showSteps() {
  const {latex} = sheet.line(sheet.selected);
  if (!latex) steps.showEmpty("Type an integral to see its steps.");
  else if (isIntegral(latex)) steps.showEmpty("The integral engine is not connected yet.");
  else steps.showEmpty("Steps are available for integrals.");
}

// ---- reading the lines ----

const READ_AFTER_MS = 120;
// A message about the line being typed waits until the typing stops.
const COMPLAIN_AFTER_MS = 700;
const isSample = new URLSearchParams(location.search).has("sample");
let results = [];
let curves = new Map();
let readTimer = 0;
let complainTimer = 0;

function drawCurves() {
  graph.setCurves(sheet.lines
    .filter((line) => !line.hidden && curves.has(line.id))
    .map((line) => ({color: line.color, fn: curves.get(line.id)})));
}

function showResults(found) {
  // Lines removed meanwhile are gone from the list as well.
  results = found.filter(({id}) => sheet.line(id));
  const compiled = compile(results);
  curves = compiled.curves;
  for (const {id, kind, plain} of results) {
    const value = compiled.values.get(id);
    list.setAnswer(id, value === undefined || plain ? "" : valueLatex(value));
    list.setGraphed(id, kind !== "value");
    if (id !== sheet.selected) list.setMessage(id, messages(id));
  }
  drawCurves();
}

const messages = (id) => results.find((line) => line.id === id)?.message || "";

const reader = isSample ? null : new Reader({
  onStatus(text, state) {
    $("status").textContent = text;
    document.body.dataset.engine = state;
  },
  onResults: showResults,
});

function readSoon() {
  clearTimeout(readTimer);
  readTimer = setTimeout(() => reader.read(list.texts()), READ_AFTER_MS);
  clearTimeout(complainTimer);
  complainTimer = setTimeout(() => {
    if (sheet.line(sheet.selected)) list.setMessage(sheet.selected, messages(sheet.selected));
  }, COMPLAIN_AFTER_MS);
}

sheet.subscribe(({type, id}) => {
  $("undo").disabled = !sheet.canUndo;
  if (type !== "toggle") showSteps();
  if (isSample) return;
  if (type === "toggle") {
    drawCurves();
    return;
  }
  if (type === "edit") list.setMessage(id, "");
  if (type === "select") {
    for (const line of sheet.lines) {
      if (line.id !== sheet.selected) list.setMessage(line.id, messages(line.id));
    }
    return;
  }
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
Object.assign(window, {sheet, graph});

if (isSample) {
  const {showSample} = await import("./sample.js");
  showSample({sheet, graph, list, steps});
}
document.body.dataset.ready = "true";
