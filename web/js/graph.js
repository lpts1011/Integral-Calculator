import {trace} from "./implicit.js";
import {coordinate, drawMarks} from "./marks.js";
import {decimal, powerOfTen} from "./number.js";
import {specialPoints} from "./points.js";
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
// How near the pointer must be to a limit, in pixels, and how far it must go
// before a press is a drag.
const REACH = {mouse: 5, pen: 8, touch: 14};
const STILL = 3;
// A dragged limit is drawn to a grid line this near.
const MAGNET = 4;
// How near a click must be to a curve, or the pointer to a mark.
const NEAR_CURVE = 8;
const NEAR_MARK = 9;
// A frame that takes longer, in ms, is drawn with less detail while things move,
// and once more in full when they have stood still for a moment.
const SLOW = 11;
const REST = 150;
const GRIP = {width: 11, height: 18};
const INK = {minor: "#ececec", major: "#c8c8c8", axis: "#000", label: "#000"};

// The step near `targetPixels` wide that is 1, 2 or 5 times a power of ten.
export function niceStep(unitsPerPixel, targetPixels) {
  const wanted = unitsPerPixel * targetPixels;
  const power = 10 ** Math.floor(Math.log10(wanted));
  const factor = [1, 2, 5, 10].find((item) => item >= (wanted / power) * (1 - 1e-9));
  return factor * power;
}

export function stepLabel(value, step) {
  if (Math.abs(value) < step / 2) return "0";
  const size = Math.abs(value);
  let text;
  if (size >= 1e5 || size < 1e-3) {
    const digits = Math.max(0, Math.floor(Math.log10(size)) - Math.floor(Math.log10(step)));
    const [mantissa, exponent] = size.toExponential(Math.min(20, digits)).split("e");
    text = `${mantissa}${powerOfTen(exponent)}`;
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
    this.press = null;
    // How long the last full drawing took, and the timer for the next.
    this.cost = 0;
    this.rest = 0;
    // The key of the curve whose special points are shown, and those points.
    this.marked = null;
    this.marks = [];
    this.hovered = null;
    // What implicit.js found for each equation, by its key.
    this.traces = new Map();
    this.#listen();
    new ResizeObserver(() => this.resize()).observe(canvas.parentElement);
    this.resize();
  }

  // The limit `index` (0 or 1) of the integral on line `id` was dragged to a
  // number, written as `text`; then it was let go.
  onLimit = () => {};
  // The view was moved or zoomed.
  onView = () => {};
  onDrop = () => {};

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

  // Each: {key, id, color, fn or equation, dashed?, area?: [from, to], shapes?}.
  // shapes: the pieces of a numerical rule, {polygons: [[[x, y], ...]], points: [[x, y]]}.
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
    this.onView();
    this.redraw();
  }

  // Goes to a saved view, if it is one.
  show(view) {
    const {x, y, scale} = view ?? {};
    const good = [x, y, scale].every(Number.isFinite)
      && scale >= SCALE_LIMITS[0] && scale <= SCALE_LIMITS[1];
    if (!good) return;
    this.view = {x, y, scale};
    this.redraw();
  }

  zoomIn() { this.zoom(BUTTON_ZOOM); }
  zoomOut() { this.zoom(1 / BUTTON_ZOOM); }

  home() {
    this.view = {...START};
    this.onView();
    this.redraw();
  }

  redraw() {
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = 0;
      clearTimeout(this.rest);
      const quick = this.cost > SLOW;
      this.draw(quick);
      if (quick) this.rest = setTimeout(() => this.draw(), REST);
    });
  }

  draw(quick = false) {
    const {context: c, width, height} = this;
    if (!width || !height) return;
    const start = performance.now();
    c.setTransform(this.ratio, 0, 0, this.ratio, 0, 0);
    c.fillStyle = "#fff";
    c.fillRect(0, 0, width, height);
    const step = niceStep(1 / this.view.scale, LABEL_GAP);
    this.#grid(step);
    for (const curve of this.curves) this.#area(curve);
    this.#trace(quick);
    for (const curve of this.curves) {
      if (curve.equation) this.#equation(curve);
      else this.#curve(curve);
    }
    this.#labels(step);
    for (const curve of this.curves) this.#grips(curve);
    this.#mark(quick);
    if (!quick) this.cost = performance.now() - start;
  }

  #trace(quick) {
    const {from, to, low, high} = this.#window();
    const view = {from, to, low, high, scale: this.view.scale};
    this.traces = new Map(this.curves.filter(({equation}) => equation).map(
      ({key, equation}) => [key, trace(equation, view, quick)]));
  }

  // The special points of the curve that was clicked.
  #mark(quick) {
    const {context: c, view} = this;
    const withLines = (curve) => ({...curve, segments: this.traces.get(curve.key)?.segments});
    const curve = this.curves.find(({key}) => key === this.marked);
    if (!curve || quick) {
      this.marks = [];
      return;
    }
    const others = this.curves.filter((other) => other !== curve).map(withLines);
    const window = {...this.#window(), scale: view.scale};
    this.marks = specialPoints(withLines(curve), others, window).map(([gx, gy]) => ({
      ...this.toScreen(gx, gy),
      text: `(${coordinate(gx, view.scale)}, ${coordinate(gy, view.scale)})`,
    }));
    drawMarks(c, this.marks, curve.color, this.#markAt(this.hovered), this);
  }

  #markAt(point) {
    if (!point) return null;
    const away = ({x, y}) => Math.hypot(x - point.x, y - point.y);
    const near = this.marks.filter((mark) => away(mark) <= NEAR_MARK);
    return near.sort((a, b) => away(a) - away(b))[0] ?? null;
  }

  // The key of the curve nearest to a pixel, or null when none is near.
  #curveAt({x, y}) {
    let best = null;
    const {scale} = this.view;
    const from = this.toGraph(x - 2 * NEAR_CURVE, 0).x;
    const to = this.toGraph(x + 2 * NEAR_CURVE, 0).x;
    const consider = (key, a, b) => {
      const [dx, dy] = [b.x - a.x, b.y - a.y];
      const along = ((x - a.x) * dx + (y - a.y) * dy) / (dx * dx + dy * dy || 1);
      const t = Math.max(0, Math.min(1, along));
      const away = Math.hypot(x - a.x - t * dx, y - a.y - t * dy);
      if (away <= NEAR_CURVE && (!best || away <= best.away)) best = {key, away};
    };
    for (const {key, fn} of this.curves) {
      if (!fn) {
        const {segments, dots} = this.traces.get(key) ?? {segments: [], dots: []};
        const reach = 4 * NEAR_CURVE / scale;
        for (let i = 0; i < segments.length; i += 4) {
          if (segments[i] < from - reach || segments[i] > to + reach) continue;
          consider(key, this.toScreen(segments[i], segments[i + 1]),
            this.toScreen(segments[i + 2], segments[i + 3]));
        }
        for (let i = 0; i < dots.length; i += 2) {
          const dot = this.toScreen(dots[i], dots[i + 1]);
          consider(key, dot, dot);
        }
        continue;
      }
      for (const piece of sample(fn, {...this.#window(), from, to})) {
        const points = piece.map(([px, py]) => ({x: this.toScreen(px, 0).x, y: this.#height(py)}));
        for (let i = 1; i < points.length; i += 1) consider(key, points[i - 1], points[i]);
      }
    }
    return best?.key ?? null;
  }

  // Calls fn(value, pixel) for each multiple of `step` in view.
  #each(axis, step, fn) {
    const low = axis === "x" ? this.toGraph(0, 0).x : this.toGraph(0, this.height).y;
    const high = axis === "x" ? this.toGraph(this.width, 0).x : this.toGraph(0, 0).y;
    for (let n = Math.ceil(low / step); n <= Math.floor(high / step); n += 1) {
      fn(n * step, axis === "x" ? this.toScreen(n * step, 0).x : this.toScreen(0, n * step).y);
    }
  }

  #minor(step) {
    const leading = Math.round(step / 10 ** Math.floor(Math.log10(step) + 1e-9));
    return step / (leading === 2 ? 4 : 5);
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
    lines(this.#minor(step), INK.minor);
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
  #area({color, fn, area, shapes}) {
    if (!area || area.some(Number.isNaN)) return;
    const {context: c} = this;
    const view = this.#window();
    const [from, to] = [Math.min(...area), Math.max(...area)];
    const left = Math.max(from, view.from);
    const right = Math.min(to, view.to);
    if (shapes?.polygons.length) this.#pieces(shapes, color);
    else if (left < right) {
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

  // The lines, single points and areas where an equation holds.
  #equation({key, color}) {
    const {context: c} = this;
    const {segments, dots, areas} = this.traces.get(key);
    c.fillStyle = color;
    if (areas.length) {
      c.globalAlpha = .18;
      c.beginPath();
      for (let i = 0; i < areas.length; i += 4) {
        const corner = this.toScreen(areas[i], areas[i + 1]);
        const [wide, tall] = [areas[i + 2] * this.view.scale, areas[i + 3] * this.view.scale];
        c.rect(corner.x, corner.y - tall, wide, tall);
      }
      c.fill();
      c.globalAlpha = 1;
    }
    for (let i = 0; i < dots.length; i += 2) {
      const {x, y} = this.toScreen(dots[i], dots[i + 1]);
      c.fillRect(x - 1, y - 1, 2, 2);
    }
    c.beginPath();
    for (let i = 0; i < segments.length; i += 4) {
      const from = this.toScreen(segments[i], segments[i + 1]);
      const to = this.toScreen(segments[i + 2], segments[i + 3]);
      c.moveTo(from.x, from.y);
      c.lineTo(to.x, to.y);
    }
    c.strokeStyle = color;
    c.lineWidth = key === this.marked ? 3 : 2;
    c.lineCap = "round";
    c.stroke();
  }

  // A raised tab at the foot of each limit, like those on a ruler.
  #grips({area, color}) {
    const {context: c} = this;
    for (const x of (area || []).filter(Number.isFinite)) {
      const left = Math.round(this.toScreen(x, 0).x) - (GRIP.width - 1) / 2;
      const top = this.height - GRIP.height;
      if (left < -GRIP.width || left > this.width) continue;
      const box = (inset, ink) => {
        c.fillStyle = ink;
        c.fillRect(left + inset, top + inset, GRIP.width - 2 * inset, GRIP.height - inset);
      };
      box(0, "#000");
      box(1, "#fff");
      c.fillStyle = "#c0c0c0";
      c.fillRect(left + 2, top + 2, GRIP.width - 4, GRIP.height - 2);
      c.fillStyle = "#808080";
      c.fillRect(left + GRIP.width - 2, top + 1, 1, GRIP.height - 1);
      c.fillStyle = color;
      c.fillRect(left + 4, top + 5, GRIP.width - 8, GRIP.height - 9);
    }
  }

  // The limit near a pixel: {id, index}, or null.
  #limitAt(across, reach) {
    let best = null;
    for (const {id, area} of this.curves) {
      (area || []).forEach((x, index) => {
        if (!Number.isFinite(x)) return;
        const away = Math.abs(this.toScreen(x, 0).x - across);
        // Of two at the same place, the later one is drawn on top. An upper limit
        // at its lower one can then be pulled away from it again.
        if (away <= reach && (!best || away <= best.away)) best = {id, index, away};
      });
    }
    return best;
  }

  // The number for a limit at a pixel: a grid line, or a round number near it.
  #limitText(across) {
    const unit = 1 / this.view.scale;
    const round = 10 ** Math.floor(Math.log10(unit));
    const grid = this.#minor(niceStep(unit, LABEL_GAP));
    const {x} = this.toGraph(across, 0);
    const line = Math.round(x / grid) * grid;
    return decimal(Math.abs(line - x) <= MAGNET * unit ? line : x, round);
  }

  // The rectangles or trapezoids of a numerical rule, and where it looked.
  #pieces({polygons, points}, color) {
    const {context: c} = this;
    c.beginPath();
    for (const polygon of polygons) {
      polygon.forEach(([x, y], i) => {
        const across = this.toScreen(x, 0).x;
        if (i) c.lineTo(across, this.#height(y));
        else c.moveTo(across, this.#height(y));
      });
    }
    c.fillStyle = c.strokeStyle = color;
    c.globalAlpha = .18;
    c.fill();
    c.globalAlpha = .7;
    c.lineWidth = 1;
    c.stroke();
    c.globalAlpha = 1;
    c.beginPath();
    for (const [x, y] of points) {
      const at = this.toScreen(x, y);
      if (Math.abs(at.y) < FAR) c.rect(at.x - 2, at.y - 2, 4, 4);
    }
    c.fill();
  }

  // Pixels from the top, kept within what a canvas can draw.
  #height(y) {
    return Math.max(-FAR, Math.min(FAR, this.toScreen(0, y).y));
  }

  #curve({key, color, fn, dashed}) {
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
    c.lineWidth = key === this.marked ? 3 : 2;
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
    const at = (event) => {
      const box = canvas.getBoundingClientRect();
      return {x: event.clientX - box.left, y: event.clientY - box.top};
    };
    canvas.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 || this.press) return;
      canvas.setPointerCapture(event.pointerId);
      const start = at(event);
      const limit = this.#limitAt(start.x, REACH[event.pointerType] ?? REACH.mouse);
      this.press = {pointer: event.pointerId, start, last: start, moved: false, limit};
      if (!limit) canvas.classList.add("moving");
    });
    canvas.addEventListener("pointermove", (event) => {
      const {press} = this;
      const now = at(event);
      if (!press) {
        const onLimit = this.#limitAt(now.x, REACH.mouse) !== null;
        canvas.classList.toggle("on-limit", onLimit);
        canvas.classList.toggle("on-curve", !onLimit && this.#curveAt(now) !== null);
        const before = this.#markAt(this.hovered);
        this.hovered = now;
        if (this.#markAt(now) !== before) this.draw();
        return;
      }
      if (press.pointer !== event.pointerId) return;
      press.moved ||= Math.hypot(now.x - press.start.x, now.y - press.start.y) > STILL;
      if (!press.moved) return;
      if (press.limit) {
        this.onLimit(press.limit.id, press.limit.index, this.#limitText(now.x));
        return;
      }
      this.view.x -= (now.x - press.last.x) / this.view.scale;
      this.view.y += (now.y - press.last.y) / this.view.scale;
      press.last = now;
      this.onView();
      this.redraw();
    });
    const release = (event) => {
      const {press} = this;
      if (press?.pointer !== event.pointerId) return;
      this.press = null;
      canvas.classList.remove("moving");
      if (event.type !== "pointerup") {
        if (press.limit && press.moved) this.onDrop();
      } else if (!press.moved) {
        // Clicking a curve shows its special points; clicking beside it, none.
        this.marked = this.#curveAt(press.start);
        this.draw();
      } else if (press.limit) this.onDrop();
    };
    canvas.addEventListener("pointerup", release);
    canvas.addEventListener("lostpointercapture", release);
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
