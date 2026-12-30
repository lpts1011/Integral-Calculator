import {curvePath, stretchEquation} from "./numerics.js";
import {trace} from "./implicit.js";
import {exactText} from "./exact.js";
import {coordinate, drawMarks} from "./marks.js";
import {decimal, powerOfTen} from "./number.js";
import {specialPoints, zeros} from "./points.js";
import {sample} from "./sampler.js";

// The graph: a view that moves and zooms, its grid and axes, and curves given
// as JavaScript functions. It knows nothing about lines or the engine.
const SAMPLES_PER_PIXEL = 2;
// Canvas lines go wrong with much larger coordinates.
const FAR = 1e5;
const LABEL_GAP = 90;  // Wanted distance between labelled grid lines, in pixels.
// The centre of the view, the pixels per unit along x, and how many times as many
// there are along y. Only Fit and a drawn rectangle change that from 1.
const START = {x: 0, y: 0, scale: 45, stretch: 1};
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
// Below this width the legend would cover the curve (see onLegend).
const LEGEND_ROOM = 480;
const AREAS = {above: "#008000", below: "#c00000", zero: "#800000"};
const MARGIN = 0.12;
const MOST_VIEWS = 50;
// The slope field: the wanted distance between its marks, and their share of it.
const SLOPE_GAP = 22;
const SLOPE_SIZE = .62;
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
    // The key of the integral whose area is green and red, and the animation on it.
    this.signed = null;
    this.sweep = null;
    // Whether the next drag draws a rectangle to zoom into.
    this.boxZoom = false;
    // What is known about exact coordinates (exact.js): (curve, others, points, scale).
    this.exactPoints = (curve, others, points) => points.map(() => null);
    this.marks = [];
    this.hovered = null;
    // What implicit.js found for each equation, by its key.
    this.traces = new Map();
    this.#listen();
    new ResizeObserver(() => this.resize()).observe(canvas.parentElement);
    this.resize();
  }

  // The lines of the legend that belong below the graph, {ink, text}; [] for none.
  onLegend = () => {};
  // The limit `index` (0 or 1) of the integral on line `id` was dragged to a
  // number, written as `text`; then it was let go.
  onLimit = () => {};
  // The view was moved or zoomed; the rectangle was used; the pointer is at x.
  onView = () => {};
  onBox = () => {};
  onHover = () => {};
  onDrop = () => {};

  toScreen(x, y) {
    const {view} = this;
    return {
      x: this.width / 2 + (x - view.x) * view.scale,
      y: this.height / 2 - (y - view.y) * view.scale * view.stretch,
    };
  }

  toGraph(x, y) {
    const {view} = this;
    return {
      x: view.x + (x - this.width / 2) / view.scale,
      y: view.y - (y - this.height / 2) / view.scale / view.stretch,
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
    view.y = fixed.y + (at.y - this.height / 2) / view.scale / view.stretch;
    this.onView();
    this.redraw();
  }

  // Goes to a saved view, if it is one.
  show(view = START) {
    const {x, y, scale, stretch = 1} = view ?? {};
    const good = [x, y, scale, stretch].every(Number.isFinite)
      && scale >= SCALE_LIMITS[0] && scale <= SCALE_LIMITS[1] && stretch > 0;
    if (!good) return;
    this.view = {x, y, scale, stretch};
    this.#visited = [{...this.view}];
    this.#place = 0;
    this.redraw();
  }

  // Shows everything between two corners of the graph.
  showRange(from, to, low, high) {
    const scale = this.width / (to - from);
    const stretch = this.height / (high - low) / scale;
    if (![scale, stretch].every((item) => Number.isFinite(item) && item > 0)) return;
    this.view = {x: (from + to) / 2, y: (low + high) / 2, scale, stretch};
    this.onView();
    this.redraw();
  }

  // The integral on line `id` with room around it, or the curve in the width of the
  // view. A pole does not count for the height.
  fit(id) {
    const field = this.curves.find((item) => item.id === id && item.slopes);
    if (field) {
      // The range that was typed, and what is in view where nothing was.
      const seen = {x: [this.toGraph(0, 0).x, this.toGraph(this.width, 0).x],
        y: [this.toGraph(0, this.height).y, this.toGraph(0, 0).y]};
      const [[from, to], [low, high]] = ["x", "y"].map((axis) => {
        const typed = field.domain[axis];
        const [a, b] = typed.map((end, i) => end ?? seen[axis][i]);
        const room = (i) => (typed[i] === null ? 0 : MARGIN / 2 * (b - a));
        return a < b ? [a - room(0), b + room(1)] : seen[axis];
      });
      this.showRange(from, to, low, high);
      return;
    }
    // The antiderivative, if only that is shown.
    const own = this.curves.filter((item) => item.id === id && item.fn);
    const curve = own.find((item) => !item.dashed) ?? own[0];
    if (!curve) return;
    let [from, to] = [this.toGraph(0, 0).x, this.toGraph(this.width, 0).x];
    if (curve.area?.every(Number.isFinite) && curve.area[0] !== curve.area[1]) {
      [from, to] = [Math.min(...curve.area), Math.max(...curve.area)];
      const room = MARGIN * (to - from);
      [from, to] = [from - room, to + room];
    }
    const values = Array.from({length: 1000}, (_, i) => curve.fn(from + ((to - from) * (i + .5)) / 1000))
      .filter(Number.isFinite).sort((a, b) => a - b);
    if (!values.length) return;
    const quantile = (share) => values[Math.round(share * (values.length - 1))];
    const [q1, q3] = [quantile(.1), quantile(.9)];
    const usual = 4 * (q3 - q1);
    let low = Math.min(0, Math.max(values[0], usual ? q1 - usual : values[0]));
    let high = Math.max(0, Math.min(values.at(-1), usual ? q3 + usual : values.at(-1)));
    if (low === high) [low, high] = [low - 1, high + 1];
    const room = MARGIN * (high - low);
    this.showRange(from, to, low - room, high + room);
  }

  // ---- earlier views ----

  #visited = [{...START}];
  #place = 0;
  #settling = 0;

  // A view is remembered once it has stood still for a moment.
  #remember() {
    clearTimeout(this.#settling);
    this.#settling = setTimeout(() => this.#arrive(), 300);
  }

  #arrive() {
    clearTimeout(this.#settling);
    const now = this.#visited[this.#place];
    if (Object.keys(START).every((key) => now[key] === this.view[key])) return;
    this.#visited = [...this.#visited.slice(0, this.#place + 1), {...this.view}].slice(-MOST_VIEWS);
    this.#place = this.#visited.length - 1;
  }

  // One view back (-1) or forward (1).
  travel(step) {
    // The view may not have stood still for long enough yet.
    this.#arrive();
    const view = this.#visited[this.#place + step];
    if (!view) return;
    this.#place += step;
    this.view = {...view};
    this.onView();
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
    this.#remember();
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
    const {scale, stretch} = this.view;
    const step = {
      x: niceStep(1 / scale, LABEL_GAP),
      y: niceStep(1 / scale / stretch, stretch === 1 ? LABEL_GAP : LABEL_GAP * .6)};
    this.#grid(step);
    for (const curve of this.curves) this.#area(curve);
    for (const curve of this.curves) if (curve.slopes) this.#slopes(curve);
    this.#trace(quick);
    for (const curve of this.curves) {
      if (curve.equation) this.#equation(curve);
      else if (curve.fn) this.#curve(curve);
    }
    this.#labels(step);
    for (const curve of this.curves) this.#grips(curve);
    this.#mark(quick);
    this.#legend();
    this.#sweep();
    this.#rectangle();
    if (!quick) this.cost = performance.now() - start;
  }

  // implicit.js and points.js work with as many pixels per unit along y as along x.
  // So they get the curves stretched, and what they find has stretched heights.
  #stretched() {
    const {stretch, scale} = this.view;
    const window = this.#window();
    return {
      ...window, low: window.low * stretch, high: window.high * stretch, scale, yScale: scale};
  }

  #stretch({fn, equation, ...curve}) {
    const {stretch} = this.view;
    return {
      ...curve,
      fn: fn && ((x) => fn(x) * stretch),
      equation: equation && stretchEquation(equation, stretch),
      segments: this.traces.get(curve.key)?.segments,
    };
  }

  // One result per live function and purpose. Never retain earlier views.
  #paths = new WeakMap();
  #fills = new WeakMap();
  #contours = new WeakMap();
  #roots = new WeakMap();

  resetSamples() {
    this.#paths = new WeakMap();
    this.#fills = new WeakMap();
    this.#contours = new WeakMap();
    this.#roots = new WeakMap();
    this.redraw();
  }

  #samples(cache, fn, view, compute) {
    const old = cache.get(fn);
    if (old && Object.keys(view).every(k => old.view[k] === view[k])) return old.result;
    const result = compute();
    cache.set(fn, {view, result});
    return result;
  }

  #path(cache, fn, view) {
    return this.#samples(cache, fn, view, () => {
      const path = curvePath(fn, view);
      if (path) return path;
      const flat = [];
      for (const piece of sample(fn, view)) {
        for (const [x, y] of piece) flat.push(x, y);
        flat.push(NaN, NaN);
      }
      return flat;
    });
  }

  #trace(quick) {
    const window = {...this.#stretched(), stretch:this.view.stretch, quick};
    this.traces = new Map(this.curves.filter(({equation}) => equation).map(
      curve => [curve.key, this.#samples(this.#contours, curve.equation, window,
        () => trace(this.#stretch(curve).equation, window, quick))]));
  }

  // The special points of the curve that was clicked.
  #mark(quick) {
    const {context: c, view} = this;
    const curve = this.curves.find(({key}) => key === this.marked);
    if (!curve || quick) {
      this.marks = [];
      return;
    }
    const others = this.curves.filter((other) => other !== curve && !other.slopes);
    const found = specialPoints(this.#stretch(curve), others.map((item) => this.#stretch(item)),
      this.#stretched()).map(([gx, tall]) => [gx, tall / view.stretch]);
    const exact = this.exactPoints(curve, others, found, view.scale * Math.max(1, view.stretch));
    this.marks = found.map(([gx, gy], i) => {
      const [across, up] = [coordinate(gx, view.scale), coordinate(gy, view.scale * view.stretch)];
      return {
        ...this.toScreen(gx, gy), text: `(${across}, ${up})`, exact: exactText(exact[i], across, up)};
    });
    drawMarks(c, this.marks, curve.color, this.#markAt(this.hovered), this);
  }

  #markAt(point) {
    if (!point) return null;
    const away = ({x, y}) => Math.hypot(x - point.x, y - point.y);
    const near = this.marks.filter((mark) => away(mark) <= NEAR_MARK);
    return near.sort((a, b) => away(a) - away(b))[0] ?? null;
  }

  // Index only geometry actually drawn. A path is immutable and replaced
  // whenever its samples change. Each strip includes the click tolerance.
  #strips = new WeakMap();

  #near(path, stride, x) {
    const width = 32;
    let strips = this.#strips.get(path);
    if (!strips) {
      strips = new Map();
      const screen = value => this.width / 2 + (value - this.view.x) * this.view.scale;
      for (let i = 0; i + 3 < path.length; i += stride) {
        const a = screen(path[i]), b = screen(path[i+2]);
        if (!Number.isFinite(a) || !Number.isFinite(b)) continue;
        const left = Math.max(0, Math.min(a,b) - NEAR_CURVE);
        const right = Math.min(this.width, Math.max(a,b) + NEAR_CURVE);
        for (let j = Math.floor(left / width); j <= Math.floor(right / width); j++) {
          if (!strips.has(j)) strips.set(j, []);
          strips.get(j).push(i);
        }
      }
      this.#strips.set(path, strips);
    }
    return strips.get(Math.floor(x / width)) ?? [];
  }

  #curveAt({x, y}) {
    let best = null;
    const {stretch} = this.view;
    const consider = (key, a, b) => {
      if (y < Math.min(a.y,b.y) - NEAR_CURVE || y > Math.max(a.y,b.y) + NEAR_CURVE) return;
      const dx = b.x - a.x, dy = b.y - a.y;
      const along = ((x - a.x) * dx + (y - a.y) * dy) / (dx * dx + dy * dy || 1);
      const t = Math.max(0, Math.min(1, along));
      const away = (x - a.x - t * dx) ** 2 + (y - a.y - t * dy) ** 2;
      if (away <= NEAR_CURVE ** 2 && (!best || away <= best.away)) best = {key, away};
    };
    for (const {key, fn} of this.curves) {
      const trace = this.traces.get(key);
      const path = fn ? this.#path(this.#paths, fn, this.#window()) : trace?.segments;
      if (!path) continue;
      for (const i of this.#near(path, fn ? 2 : 4, x)) {
        const factor = fn ? 1 : stretch;
        consider(key, this.toScreen(path[i], path[i+1] / factor),
          this.toScreen(path[i+2], path[i+3] / factor));
      }
      if (!fn) for (let i = 0; i < trace.dots.length; i += 2) {
        const dot = this.toScreen(trace.dots[i], trace.dots[i+1] / stretch);
        consider(key, dot, dot);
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
    const lines = (sizeX, sizeY, color) => {
      c.beginPath();
      // Half pixels keep one-pixel lines sharp.
      this.#each("x", sizeX, (_, x) => { c.moveTo(Math.round(x) + .5, 0); c.lineTo(Math.round(x) + .5, height); });
      this.#each("y", sizeY, (_, y) => { c.moveTo(0, Math.round(y) + .5); c.lineTo(width, Math.round(y) + .5); });
      c.strokeStyle = color;
      c.lineWidth = 1;
      c.stroke();
    };
    lines(this.#minor(step.x), this.#minor(step.y), INK.minor);
    lines(step.x, step.y, INK.major);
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
    this.#each("x", step.x, (value, x) => {
      const text = stepLabel(value, step.x);
      if (text !== "0" && x > 14 && x < width - 14) write(text, x, row);
    });
    c.textBaseline = "middle";
    c.textAlign = "right";
    this.#each("y", step.y, (value, y) => {
      const text = stepLabel(value, step.y);
      const room = c.measureText(text).width;
      const column = Math.min(width - 6, Math.max(room + 6, origin.x - 7));
      if (text !== "0" && y > 10 && y < height - 10) write(text, column, y);
    });
    if (origin.x > 14 && origin.x < width && origin.y > 0 && origin.y < height - 18) {
      c.textBaseline = "top";
      write("0", origin.x - 7, origin.y + 6);
    }
  }

  // A short line at each point of a grid, as steep as dy/dx says there. The points are
  // round numbers, so they keep their places while the graph is moved.
  #slopes({slopes, domain, color}) {
    const {context: c, view: {scale, stretch}} = this;
    const view = this.#window();
    const tall = scale * stretch;
    const [low, high] = [this.toGraph(0, this.height).y, this.toGraph(0, 0).y];
    const range = ([from, to], [first, last], step) => {
      // Rounding must not take away the marks at the ends.
      const start = Math.ceil(Math.max(first, from ?? first) / step - 1e-9);
      const end = Math.floor(Math.min(last, to ?? last) / step + 1e-9);
      return Array.from({length: Math.max(0, end - start + 1)}, (_, i) => (start + i) * step);
    };
    const [across, up] = [niceStep(1 / scale, SLOPE_GAP), niceStep(1 / tall, SLOPE_GAP)];
    const half = SLOPE_SIZE / 2 * Math.min(across * scale, up * tall);
    const heights = range(domain.y, [low, high], up);
    c.beginPath();
    for (const x of range(domain.x, [view.from, view.to], across)) {
      for (const y of heights) {
        const slope = slopes(x, y);
        if (Number.isNaN(slope)) continue;
        const at = this.toScreen(x, y);
        // In pixels; an endless slope is upright.
        const angle = Math.atan(slope * stretch);
        const [dx, dy] = [half * Math.cos(angle), half * Math.sin(angle)];
        c.moveTo(at.x - dx, at.y + dy);
        c.lineTo(at.x + dx, at.y - dy);
      }
    }
    c.strokeStyle = color;
    c.lineWidth = 1.5;
    c.lineCap = "butt";
    c.stroke();
  }

  // Between the curve and the x axis, from one limit to the other.
  #area({key, color, fn, area, shapes}) {
    if (!area || area.some(Number.isNaN)) return;
    const signed = key === this.signed ? 1 : 0;
    if (this.sweep && signed) {
      this.#limits(color, area);
      return;
    }
    const {context: c} = this;
    const view = this.#window();
    const [from, to] = [Math.min(...area), Math.max(...area)];
    const left = Math.max(from, view.from);
    const right = Math.min(to, view.to);
    if (shapes?.polygons.length) this.#pieces(shapes, color);
    else if (left < right) {
      this.#fill(fn, left, right, view, signed, color);
    }
    this.#limits(color, area);
  }

  // Between the curve and the x axis: in one colour, or with `signed` 1 green above
  // and red below. With -1 it is the other way round, as when the line moves left.
  #fill(fn, left, right, view, signed, color) {
    const {context: c} = this;
    const zero = this.#height(0);
    const path = this.#path(this.#fills, fn, {...view, from:left, to:right});
    const inks = [AREAS.above, AREAS.below];
    if (signed < 0) inks.reverse();
    const parts = signed ? [[inks[0], (y) => Math.max(0, y)], [inks[1], (y) => Math.min(0, y)]]
      : [[color, (y) => y]];
    for (const [ink, part] of parts) {
      c.beginPath();
      // Each NaN pair ends a branch. Replace the outer grid samples
      // with exact limits, including when a limit is a singularity.
      let first = 0;
      for (let end = 0; end < path.length; end += 2) {
        if (!Number.isNaN(path[end])) continue;
        let count = 0, lastX;
        for (let i = first; i < end; i += 2) {
          let x = path[i], y = path[i + 1];
          if (x <= left) {
            if (i !== first) continue;
            x = left;
            y = fn(x);
          } else if (x >= right) {
            if (i !== end - 2) continue;
            x = right;
            y = fn(x);
          }
          if (!Number.isFinite(y)) continue;
          lastX = this.toScreen(x, 0).x;
          if (!count++) c.moveTo(lastX, zero);
          c.lineTo(lastX, this.#height(part(y)));
        }
        if (count) {
          c.lineTo(lastX, zero);
          c.closePath();
        }
        first = end + 2;
      }
      c.fillStyle = ink;
      c.globalAlpha = signed ? .25 : .18;
      c.fill();
      c.globalAlpha = 1;
    }
  }

  // The limits themselves, over the whole height.
  #limits(color, area) {
    const {context: c} = this;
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
        const corner = this.toScreen(areas[i], areas[i + 1] / this.view.stretch);
        const [wide, tall] = [areas[i + 2] * this.view.scale, areas[i + 3] * this.view.scale];
        c.rect(corner.x, corner.y - tall, wide, tall);
      }
      c.fill();
      c.globalAlpha = 1;
    }
    for (let i = 0; i < dots.length; i += 2) {
      const {x, y} = this.toScreen(dots[i], dots[i + 1] / this.view.stretch);
      c.fillRect(x - 1, y - 1, 2, 2);
    }
    c.beginPath();
    for (let i = 0; i < segments.length; i += 4) {
      const from = this.toScreen(segments[i], segments[i + 1] / this.view.stretch);
      const to = this.toScreen(segments[i + 2], segments[i + 3] / this.view.stretch);
      c.moveTo(from.x, from.y);
      c.lineTo(to.x, to.y);
    }
    c.strokeStyle = color;
    c.lineWidth = key === this.marked ? 3 : 2;
    c.lineCap = "round";
    c.stroke();
  }

  // What the two colours of the selected integral mean.
  #legend() {
    const curve = this.curves.find(({key}) => key === this.signed);
    if (!curve?.area || this.sweep || curve.shapes?.polygons.length) {
      this.onLegend([]);
      return;
    }
    // Its zeros, as Integral Calculator shows them.
    const {context: c} = this;
    const zeros = this.#zerosOf(curve);
    c.fillStyle = AREAS.zero;
    for (const x of zeros) {
      const at = this.toScreen(x, 0);
      c.beginPath();
      c.arc(at.x, at.y, 3.5, 0, 2 * Math.PI);
      c.fill();
    }
    const lines = [[AREAS.above, "Positive area"], [AREAS.below, "Negative area"]];
    if (zeros.length) lines.push([AREAS.zero, "Zeros"]);
    const parts = lines.map(([ink, text]) => ({ink, text}));
    const below = this.width < LEGEND_ROOM;
    this.onLegend(below ? parts : []);
    if (!below) this.#note(parts, this.width - 8, this.height - 26, 1, 1);
  }

  // More than a few dozen zeros would only be a band.
  #zerosOf(curve) {
    const view = this.#window();
    const found = this.#samples(this.#roots, curve.fn, view, () => zeros(curve.fn, view));
    return found.length <= 60 ? found : [];
  }

  // Lines of text in a box; (right, down) is the corner of the box at (x, y).
  #note(lines, x, y, right, down) {
    const {context: c} = this;
    c.font = FONT;
    const wide = Math.max(...lines.map(({ink, text}) => c.measureText(text).width + (ink ? 22 : 0))) + 14;
    const tall = lines.length * 18 + 8;
    const [left, top] = [Math.round(x - right * wide), Math.round(y - down * tall)];
    c.fillStyle = "#000";
    c.fillRect(left, top, wide, tall);
    c.fillStyle = "#ffffe1";
    c.fillRect(left + 1, top + 1, wide - 2, tall - 2);
    c.textAlign = "left";
    c.textBaseline = "middle";
    lines.forEach(({ink, text, color = "#000", bold}, i) => {
      const middle = top + 13 + i * 18;
      if (ink) {
        c.fillStyle = "#fff";
        c.fillRect(left + 7, middle - 6, 15, 11);
        c.fillStyle = ink;
        c.globalAlpha = .4;
        c.fillRect(left + 7, middle - 6, 15, 11);
        c.globalAlpha = 1;
      }
      c.font = bold ? `bold ${FONT}` : FONT;
      c.fillStyle = color;
      c.fillText(text, left + 7 + (ink ? 22 : 0), middle);
    });
  }

  // The moving line of the animation, with the area behind it (sweep.js).
  #sweep() {
    const curve = this.sweep && this.curves.find(({key}) => key === this.signed);
    if (!curve?.fn) return;
    const {context: c} = this;
    const {at, from, title, hint, adding} = this.sweep;
    const view = this.#window();
    const [left, right] = [Math.max(view.from, Math.min(at, from)), Math.min(view.to, Math.max(at, from))];
    // Going left, what lies above the axis is taken away.
    const [start, end] = curve.area ?? [0, 1];
    if (left < right) this.#fill(curve.fn, left, right, view, end < start ? -1 : 1, curve.color);
    const across = Math.round(this.toScreen(at, 0).x) + .5;
    c.beginPath();
    c.moveTo(across, 0);
    c.lineTo(across, this.height);
    c.strokeStyle = "#000080";
    c.lineWidth = 2;
    c.stroke();
    const color = adding === undefined ? "#000" : adding ? AREAS.above : AREAS.below;
    this.#note([{text: title, bold: true}, {text: hint, color}], 8, 8, 0, 0);
  }

  // The rectangle that is being drawn to zoom into it.
  #rectangle() {
    const {press, context: c} = this;
    if (!press?.box || !press.moved) return;
    const [x, y] = [Math.min(press.start.x, press.last.x), Math.min(press.start.y, press.last.y)];
    c.setLineDash([4, 3]);
    c.strokeStyle = "#000";
    c.lineWidth = 1;
    c.strokeRect(Math.round(x) + .5, Math.round(y) + .5,
      Math.round(Math.abs(press.start.x - press.last.x)), Math.round(Math.abs(press.start.y - press.last.y)));
    c.setLineDash([]);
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
    const view = this.#window();
    const path = this.#path(this.#paths, fn, view);
    c.beginPath();
    let start = true;
    for (let i = 0; i < path.length; i += 2) {
      if (Number.isNaN(path[i])) { start = true; continue; }
      const across = this.toScreen(path[i], 0).x;
      const height = this.#height(path[i + 1]);
      if (start) c.moveTo(across, height);
      else c.lineTo(across, height);
      start = false;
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
      yScale: this.view.scale * this.view.stretch,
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
      const box = this.boxZoom;
      const limit = box || this.sweep ? null
        : this.#limitAt(start.x, REACH[event.pointerType] ?? REACH.mouse);
      this.press = {pointer: event.pointerId, start, last: start, moved: false, limit, box};
      if (!limit && !box) canvas.classList.add("moving");
    });
    canvas.addEventListener("pointermove", (event) => {
      const {press} = this;
      const now = at(event);
      if (!press) {
        this.onHover(this.toGraph(now.x, 0).x);
        if (this.sweep) return;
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
      if (press.box) {
        press.last = now;
        this.redraw();
        return;
      }
      if (press.limit) {
        this.onLimit(press.limit.id, press.limit.index, this.#limitText(now.x));
        return;
      }
      this.view.x -= (now.x - press.last.x) / this.view.scale;
      this.view.y += (now.y - press.last.y) / this.view.scale / this.view.stretch;
      press.last = now;
      this.onView();
      this.redraw();
    });
    const release = (event) => {
      const {press} = this;
      if (press?.pointer !== event.pointerId) return;
      this.press = null;
      canvas.classList.remove("moving");
      if (press.box) {
        this.onBox();
        const [a, b] = [this.toGraph(press.start.x, press.start.y), this.toGraph(press.last.x, press.last.y)];
        const wide = Math.min(Math.abs(press.start.x - press.last.x), Math.abs(press.start.y - press.last.y));
        if (event.type === "pointerup" && wide > 6) {
          this.showRange(Math.min(a.x, b.x), Math.max(a.x, b.x), Math.min(a.y, b.y), Math.max(a.y, b.y));
        } else this.redraw();
        return;
      }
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
