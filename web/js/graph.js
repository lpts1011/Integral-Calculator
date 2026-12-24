import {sample} from "./sampler.js";

// The graph: a view that moves and zooms, its grid and axes, and curves given
// as JavaScript functions. It knows nothing about lines or the engine.
const SAMPLES_PER_PIXEL = 2;
// Canvas lines go wrong with much larger coordinates.
const FAR = 1e5;
const LABEL_GAP = 90;  // Wanted distance between labelled grid lines, in pixels.
const START = {x: 0, y: 0, scale: 60};  // Centre of the view, and pixels per unit.
const SCALE_LIMITS = [1e-9, 1e12];
const BUTTON_ZOOM = 1.5;
const FONT = '13px "Courier New", Courier, monospace';
const INK = {minor: "#ececec", major: "#c8c8c8", axis: "#000", label: "#000"};

// The step near `targetPixels` wide that is 1, 2 or 5 times a power of ten.
export function niceStep(unitsPerPixel, targetPixels) {
  const wanted = unitsPerPixel * targetPixels;
  const power = 10 ** Math.floor(Math.log10(wanted));
  const factor = [1, 2, 5, 10].find((item) => item >= (wanted / power) * (1 - 1e-9));
  return factor * power;
}

const SUPERSCRIPTS = {"-": "⁻", 0: "⁰", 1: "¹", 2: "²", 3: "³", 4: "⁴", 5: "⁵", 6: "⁶", 7: "⁷", 8: "⁸", 9: "⁹"};

export function stepLabel(value, step) {
  if (Math.abs(value) < step / 2) return "0";
  const size = Math.abs(value);
  let text;
  if (size >= 1e5 || size < 1e-3) {
    const digits = Math.max(0, Math.floor(Math.log10(size)) - Math.floor(Math.log10(step)));
    const [mantissa, exponent] = size.toExponential(Math.min(20, digits)).split("e");
    text = `${mantissa}×10${[...exponent.replace("+", "")].map((c) => SUPERSCRIPTS[c]).join("")}`;
  } else {
    text = size.toFixed(Math.max(0, -Math.floor(Math.log10(step) + 1e-9)));
  }
  return value < 0 ? `−${text}` : text;
}

export class GraphView {
  constructor(canvas) {
    this.canvas = canvas;
    this.context = canvas.getContext("2d");
    this.view = {...START};
    this.curves = [];
    this.width = this.height = 0;
    this.frame = 0;
    this.#listen();
    new ResizeObserver(() => this.resize()).observe(canvas.parentElement);
    this.resize();
  }

  toScreen(x, y) {
    const {view} = this;
    return {
      x: this.width / 2 + (x - view.x) * view.scale,
      y: this.height / 2 - (y - view.y) * view.scale,
    };
  }

  toGraph(x, y) {
    const {view} = this;
    return {
      x: view.x + (x - this.width / 2) / view.scale,
      y: view.y - (y - this.height / 2) / view.scale,
    };
  }

  resize() {
    const {clientWidth, clientHeight} = this.canvas.parentElement;
    const ratio = window.devicePixelRatio || 1;
    this.width = clientWidth;
    this.height = clientHeight;
    this.canvas.width = Math.round(clientWidth * ratio);
    this.canvas.height = Math.round(clientHeight * ratio);
    this.canvas.style.width = `${clientWidth}px`;
    this.canvas.style.height = `${clientHeight}px`;
    this.ratio = ratio;
    // Setting the size clears the canvas, so draw before it is shown.
    this.draw();
  }

  // Each: {color, fn, dashed?, area?: [from, to]}.
  setCurves(curves) {
    this.curves = curves;
    this.redraw();
  }

  zoom(factor, at = {x: this.width / 2, y: this.height / 2}) {
    const fixed = this.toGraph(at.x, at.y);
    const {view} = this;
    view.scale = Math.min(SCALE_LIMITS[1], Math.max(SCALE_LIMITS[0], view.scale * factor));
    view.x = fixed.x - (at.x - this.width / 2) / view.scale;
    view.y = fixed.y + (at.y - this.height / 2) / view.scale;
    this.redraw();
  }

  zoomIn() { this.zoom(BUTTON_ZOOM); }
  zoomOut() { this.zoom(1 / BUTTON_ZOOM); }

  home() {
    this.view = {...START};
    this.redraw();
  }

  redraw() {
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = 0;
      this.draw();
    });
  }

  draw() {
    const {context: c, width, height} = this;
    if (!width || !height) return;
    c.setTransform(this.ratio, 0, 0, this.ratio, 0, 0);
    c.fillStyle = "#fff";
    c.fillRect(0, 0, width, height);
    const step = niceStep(1 / this.view.scale, LABEL_GAP);
    this.#grid(step);
    for (const curve of this.curves) this.#area(curve);
    for (const curve of this.curves) this.#curve(curve);
    this.#labels(step);
  }

  // Calls fn(value, pixel) for each multiple of `step` in view.
  #each(axis, step, fn) {
    const low = axis === "x" ? this.toGraph(0, 0).x : this.toGraph(0, this.height).y;
    const high = axis === "x" ? this.toGraph(this.width, 0).x : this.toGraph(0, 0).y;
    for (let n = Math.ceil(low / step); n <= Math.floor(high / step); n += 1) {
      fn(n * step, axis === "x" ? this.toScreen(n * step, 0).x : this.toScreen(0, n * step).y);
    }
  }

  #grid(step) {
    const {context: c, width, height} = this;
    const lines = (size, color) => {
      c.beginPath();
      // Half pixels keep one-pixel lines sharp.
      this.#each("x", size, (_, x) => { c.moveTo(Math.round(x) + .5, 0); c.lineTo(Math.round(x) + .5, height); });
      this.#each("y", size, (_, y) => { c.moveTo(0, Math.round(y) + .5); c.lineTo(width, Math.round(y) + .5); });
      c.strokeStyle = color;
      c.lineWidth = 1;
      c.stroke();
    };
    const leading = Math.round(step / 10 ** Math.floor(Math.log10(step) + 1e-9));
    lines(step / (leading === 2 ? 4 : 5), INK.minor);
    lines(step, INK.major);
    const origin = this.toScreen(0, 0);
    c.beginPath();
    c.moveTo(Math.round(origin.x) + .5, 0);
    c.lineTo(Math.round(origin.x) + .5, height);
    c.moveTo(0, Math.round(origin.y) + .5);
    c.lineTo(width, Math.round(origin.y) + .5);
    c.strokeStyle = INK.axis;
    c.lineWidth = 1;
    c.stroke();
  }

  // Labels stay in view when their axis is not.
  #labels(step) {
    const {context: c, width, height} = this;
    const origin = this.toScreen(0, 0);
    c.font = FONT;
    c.lineWidth = 4;
    c.lineJoin = "round";
    c.strokeStyle = "#fff";
    c.fillStyle = INK.label;
    const write = (text, x, y) => {
      c.strokeText(text, x, y);
      c.fillText(text, x, y);
    };
    c.textBaseline = "top";
    c.textAlign = "center";
    const row = Math.min(height - 18, Math.max(4, origin.y + 6));
    this.#each("x", step, (value, x) => {
      const text = stepLabel(value, step);
      if (text !== "0" && x > 14 && x < width - 14) write(text, x, row);
    });
    c.textBaseline = "middle";
    c.textAlign = "right";
    this.#each("y", step, (value, y) => {
      const text = stepLabel(value, step);
      const room = c.measureText(text).width;
      const column = Math.min(width - 6, Math.max(room + 6, origin.x - 7));
      if (text !== "0" && y > 10 && y < height - 10) write(text, column, y);
    });
    if (origin.x > 14 && origin.x < width && origin.y > 0 && origin.y < height - 18) {
      c.textBaseline = "top";
      write("0", origin.x - 7, origin.y + 6);
    }
  }

  // Between the curve and the x axis, from one limit to the other.
  #area({color, fn, area}) {
    if (!area || area.some(Number.isNaN)) return;
    const {context: c} = this;
    const view = this.#window();
    const [from, to] = [Math.min(...area), Math.max(...area)];
    const left = Math.max(from, view.from);
    const right = Math.min(to, view.to);
    if (left < right) {
      const zero = this.#height(0);
      c.beginPath();
      for (const piece of sample(fn, {...view, from: left, to: right})) {
        const inside = piece.filter(([x]) => x > left && x < right);
        // The samples do not fall on the limits.
        if (piece[0][0] <= left) inside.unshift([left, fn(left)]);
        if (piece.at(-1)[0] >= right) inside.push([right, fn(right)]);
        const points = inside.filter(([, y]) => Number.isFinite(y));
        if (points.length < 2) continue;
        c.moveTo(this.toScreen(points[0][0], 0).x, zero);
        for (const [x, y] of points) c.lineTo(this.toScreen(x, 0).x, this.#height(y));
        c.lineTo(this.toScreen(points.at(-1)[0], 0).x, zero);
        c.closePath();
      }
      c.fillStyle = color;
      c.globalAlpha = .18;
      c.fill();
      c.globalAlpha = 1;
    }
    // The limits themselves, over the whole height.
    c.beginPath();
    for (const x of area.filter(Number.isFinite)) {
      const at = Math.round(this.toScreen(x, 0).x) + .5;
      c.moveTo(at, 0);
      c.lineTo(at, this.height);
    }
    c.strokeStyle = color;
    c.lineWidth = 1;
    c.setLineDash([3, 3]);
    c.stroke();
    c.setLineDash([]);
  }

  // Pixels from the top, kept within what a canvas can draw.
  #height(y) {
    return Math.max(-FAR, Math.min(FAR, this.toScreen(0, y).y));
  }

  #curve({color, fn, dashed}) {
    const {context: c} = this;
    const pieces = sample(fn, this.#window());
    c.beginPath();
    for (const piece of pieces) {
      piece.forEach(([x, y], i) => {
        const across = this.toScreen(x, 0).x;
        if (i) c.lineTo(across, this.#height(y));
        else c.moveTo(across, this.#height(y));
      });
    }
    c.strokeStyle = color;
    c.lineWidth = 2;
    c.lineJoin = c.lineCap = "round";
    c.setLineDash(dashed ? [8, 7] : []);
    c.stroke();
    c.setLineDash([]);
  }

  // What is in view, for the sampler.
  #window() {
    const corner = this.toGraph(0, 0);
    const other = this.toGraph(this.width, this.height);
    return {
      from: corner.x,
      to: other.x,
      low: other.y,
      high: corner.y,
      step: 1 / (this.view.scale * SAMPLES_PER_PIXEL),
      yScale: this.view.scale,
    };
  }

  #listen() {
    const {canvas} = this;
    canvas.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      canvas.setPointerCapture(event.pointerId);
      canvas.classList.add("moving");
    });
    canvas.addEventListener("pointermove", (event) => {
      if (!canvas.hasPointerCapture(event.pointerId)) return;
      this.view.x -= event.movementX / this.view.scale;
      this.view.y += event.movementY / this.view.scale;
      this.redraw();
    });
    canvas.addEventListener("lostpointercapture", () => canvas.classList.remove("moving"));
    canvas.addEventListener("wheel", (event) => {
      event.preventDefault();
      const box = canvas.getBoundingClientRect();
      const pixels = event.deltaY * (event.deltaMode === 1 ? 16 : 1);
      // A pinch on a trackpad arrives as small wheel steps with ctrl set.
      const speed = event.ctrlKey ? .01 : .0015;
      this.zoom(Math.exp(-pixels * speed), {x: event.clientX - box.left, y: event.clientY - box.top});
    }, {passive: false});
  }
}
