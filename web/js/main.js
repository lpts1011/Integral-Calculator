import {initDividers} from "./dividers.js";
import {GraphView, stepLabel} from "./graph.js";
import {isIntegral} from "./integral-entry.js";
import {LineList} from "./list.js";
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

sheet.subscribe(({type}) => {
  $("undo").disabled = !sheet.canUndo;
  if (type !== "toggle") showSteps();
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

if (new URLSearchParams(location.search).has("sample")) {
  const {showSample} = await import("./sample.js");
  showSample({sheet, graph, list, steps});
}
document.body.dataset.ready = "true";
