"use strict";
window.plotView = (() => {
  const $ = (id) => document.getElementById(id);
  const area = $("plot-area"), graph = $("graph"), readout = $("plot-readout");
  const base = new Image(), preview = document.createElement("canvas");
  base.alt = "";
  base.hidden = preview.hidden = true;
  area.prepend(base);
  area.append(preview);
  const cursor = document.createElement("div");
  cursor.id = "area-cursor";
  cursor.hidden = true;
  area.append(cursor);
  const handles = ["lower", "upper"].map((id, i) => {
    const button = document.createElement("button");
    button.id = "drag-" + id;
    button.className = "limit";
    button.title = "Drag " + id + " limit or use the arrow keys";
    button.setAttribute("aria-label", "Move " + id + " limit");
    button.dataset.label = i ? "b" : "a";
    button.onkeydown = (event) => {
      if (!["ArrowLeft", "ArrowRight"].includes(event.key) || locked() || drag) return;
      event.preventDefault();
      const [a, b] = data.limits;
      const step = Math.abs(b - a) / (event.shiftKey ? 10 : 100);
      changeLimit(id, decimal(data.limits[i] + (event.key === "ArrowLeft" ? -step : step)));
    };
    area.append(button);
    return button;
  });
  let scale = 1, x = 0, y = 0, pan, drag, tick, elapsed = 0, last = 0;
  let data, total, variable, changeLimit, box, at, stale = false;
  const finite = () => data?.limits?.every(Number.isFinite) && data.limits[0] !== data.limits[1];
  const locked = () => !box || !finite() || stale || document.body.dataset.busy === "true" || tick;
  const format = n => Number(n.toPrecision(7)).toString();
  const decimal = n => Number(n.toPrecision(12)).toLocaleString("en-US",
    {useGrouping: false, maximumSignificantDigits: 12});
  const clamp = (n, lo, hi) => Math.max(lo, Math.min(n, hi));
  const px = value => box.left + (value - data.domain[0]) * box.dx;
  const py = value => box.bottom - (value - data.range[0]) * box.dy;
  const world = event => data.domain[0] + (event.clientX - area.getBoundingClientRect().left - box.left) / box.dx;
  function position(el, value) {
    el.style.left = px(value) + "px";
    el.style.top = box.top + "px";
    el.style.height = (box.bottom - box.top) + "px";
  }
  function layout() {
    const w = area.clientWidth, h = area.clientHeight;
    if (!data || !w || !h) return;
    // The graph is a 6.4 × 4 inch figure fitted into the pane with object-fit: contain.
    const width = Math.min(w, h * 1.6) * scale, height = width / 1.6;
    const [left, bottom, rw, rh] = data.rect;
    box = {
      left: (w - width) / 2 + x + left * width,
      top: (h - height) / 2 + y + (1 - bottom - rh) * height,
      bottom: (h - height) / 2 + y + (1 - bottom) * height,
      dx: width * rw / (data.domain[1] - data.domain[0]),
      dy: height * rh / (data.range[1] - data.range[0]),
    };
    if (finite()) handles.forEach((el, i) => position(el, data.limits[i]));
    if (drag) drawPreview();
    else if (at != null) reveal(at);
  }
  new ResizeObserver(layout).observe(area);
  function transform() {
    const limit = (size, offset) => Math.sign(offset) * Math.min(Math.abs(offset), size * (scale - 1) / 2);
    x = limit(area.clientWidth, x);
    y = limit(area.clientHeight, y);
    base.style.transform = graph.style.transform = "translate(" + x + "px," + y + "px) scale(" + scale + ")";
    area.classList.toggle("zoom", scale > 1);
    layout();
  }
  $("plus").onclick = () => { scale = Math.min(8, scale * 1.3); transform(); };
  $("minus").onclick = () => { scale = Math.max(1, scale / 1.3); transform(); };
  $("home").onclick = () => { stop(); x = y = 0; scale = 1; transform(); };
  $("save").onclick = () => {
    const link = document.createElement("a");
    link.href = graph.src;
    link.download = "Integral.svg";
    link.click();
  };
  $("expand").onclick = () => {
    const full = document.body.classList.toggle("graph-only");
    $("expand").setAttribute("aria-pressed", String(full));
    $("expand").textContent = full ? "Restore columns" : "Graph only";
  };

  // Integrate the piecewise linear curve in the SVG. Never bridge a gap or
  // substitute a sampled estimate for the engine's final answer.
  function signedArea(a, b, ctx) {
    const {xs, ys} = data;
    const lo = Math.min(a, b), hi = Math.max(a, b);
    let sum = 0, gap = false;
    // Fill the positive and negative regions in two passes, avoiding seams
    // between adjacent trapezoids on high-density screens.
    const fills = ctx && [new Path2D(), new Path2D()];
    for (let i = 1; i < xs.length && xs[i - 1] < hi; i++) {
      if (xs[i] <= lo) continue;
      const u = Math.max(lo, xs[i - 1]), v = Math.min(hi, xs[i]);
      if (!Number.isFinite(ys[i - 1]) || !Number.isFinite(ys[i])) { gap = true; continue; }
      const slope = (ys[i] - ys[i - 1]) / (xs[i] - xs[i - 1]);
      const l = ys[i - 1] + slope * (u - xs[i - 1]), r = ys[i - 1] + slope * (v - xs[i - 1]);
      sum += (l + r) * (v - u) / 2;
      if (fills) {
        const path = fills[l + r > 0 ? 1 : 0];
        path.moveTo(px(u), py(0));
        path.lineTo(px(u), py(l));
        path.lineTo(px(v), py(r));
        path.lineTo(px(v), py(0));
        path.closePath();
      }
    }
    if (fills) {
      ctx.fillStyle = "#a0000032";
      ctx.fill(fills[0]);
      ctx.fillStyle = "#00800032";
      ctx.fill(fills[1]);
    }
    return gap ? NaN : (a > b ? -sum : sum);
  }
  function drawPreview() {
    const limits = data.limits.slice();
    limits[drag.index] = drag.value;
    position(handles[drag.index], drag.value);
    const ratio = window.devicePixelRatio || 1;
    const width = Math.round(area.clientWidth * ratio), height = Math.round(area.clientHeight * ratio);
    if (preview.width !== width) preview.width = width;
    if (preview.height !== height) preview.height = height;
    const ctx = preview.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, area.clientWidth, area.clientHeight);
    const value = signedArea(...limits, ctx);
    preview.hidden = base.hidden = false;
    graph.style.visibility = "hidden";
    readout.textContent = "a = " + format(limits[0]) + "    b = " + format(limits[1]) +
      "    Area ≈ " + (Number.isFinite(value) ? format(value) : "—");
  }
  function cancelDrag() {
    if (!drag) return;
    drag = null;
    stop();
    layout();
  }
  area.onpointerdown = e => {
    if (e.button !== 0 || drag || pan) return;
    const index = handles.indexOf(e.target);
    if (index !== -1 && !locked()) {
      stop();
      drag = {index, value: data.limits[index], start: e.clientX};
    } else if (scale > 1) pan = [e.clientX - x, e.clientY - y];
    else return;
    e.preventDefault();
    area.setPointerCapture(e.pointerId);
  };
  area.onpointermove = e => {
    if (drag && area.hasPointerCapture(e.pointerId)) {
      const step = 10 ** Math.floor(Math.log10(1 / box.dx));
      const raw = data.limits[drag.index] + (e.clientX - drag.start) / box.dx;
      drag.value = clamp(Math.round(raw / step) * step, ...data.domain);
      drawPreview();
    } else if (pan && area.hasPointerCapture(e.pointerId)) {
      x = e.clientX - pan[0];
      y = e.clientY - pan[1];
      transform();
    } else if (!tick && elapsed === 5000 && !drag) {
      reveal(clamp(world(e), Math.min(...data.limits), Math.max(...data.limits)));
    }
  };
  area.onpointerup = e => {
    if (!drag || !area.hasPointerCapture(e.pointerId)) return;
    const {index, value, start} = drag;
    cancelDrag();
    if (Math.abs(e.clientX - start) >= 2 && !locked() && value !== data.limits[index] && Number.isFinite(value)) {
      changeLimit(index ? "upper" : "lower", decimal(value));
    }
  };
  area.onlostpointercapture = () => { pan = null; cancelDrag(); };
  area.onpointerleave = () => { if (elapsed === 5000) reveal(data.limits[1]); };
  addEventListener("keydown", e => {
    if (e.key === "Escape" && drag) { e.stopImmediatePropagation(); cancelDrag(); }
  }, true);

  function reveal(value) {
    at = value;
    const [a, b] = data.limits;
    const cut = clamp((px(value) - x - area.clientWidth / 2) / scale + area.clientWidth / 2,
      0, area.clientWidth);
    graph.style.clipPath = b < a ? "inset(0 0 0 " + cut + "px)" :
      "inset(0 " + (area.clientWidth - cut) + "px 0 0)";
    base.hidden = cursor.hidden = false;
    position(cursor, value);
    const sum = value === b ? total : signedArea(a, value);
    const hint = value === b ? "    Move along the graph to inspect." : "";
    readout.textContent = variable + " = " + format(value) + "    " +
      (value === b ? "Total: " : "Area so far ≈ ") + format(sum) + hint;
  }
  function pause() {
    cancelAnimationFrame(tick);
    tick = last = 0;
    $("play").textContent = elapsed && elapsed < 5000 ? "▶ Resume" : "▶ Animate";
  }
  function stop() {
    elapsed = 0;
    at = drag = pan = null;
    pause();
    graph.style.clipPath = graph.style.visibility = "";
    base.hidden = preview.hidden = cursor.hidden = true;
    readout.textContent = stale ? "Recalculate to move the limits." : "Drag a or b to change a limit.";
  }
  function animate(now) {
    elapsed = Math.min(5000, elapsed + (last ? now - last : 0) * parseFloat($("speed").value));
    last = now;
    const [a, b] = data.limits;
    reveal(elapsed === 5000 ? b : a + (b - a) * elapsed / 5000);
    if (elapsed === 5000) pause();
    else tick = requestAnimationFrame(animate);
  }
  $("play").onclick = () => {
    if (tick) return pause();
    if (!box) return;
    if (elapsed === 5000) stop();
    $("play").textContent = "Ⅱ Pause";
    tick = requestAnimationFrame(animate);
  };
  function set(next, answer, letter, commit) {
    box = null;
    data = next;
    total = answer;
    variable = letter;
    changeLimit = commit;
    $("home").onclick();
    for (const id of ["home", "save", "plus", "minus"]) $(id).disabled = !data;
    for (const handle of handles) handle.hidden = !finite();
    readout.hidden = !finite();
    base.removeAttribute("src");
    const estimate = finite() ? signedArea(...data.limits) : NaN;
    const reliable = Number.isFinite(total) && Number.isFinite(estimate)
      && Math.abs(estimate - total) <= 0.001 * Math.max(1, Math.abs(total));
    $("play").disabled = $("speed").disabled = !reliable;
    if (!finite()) return;
    const clean = data.svg.replace(/<g id="(integral-area-|rule-|bound-)/g, '<g visibility="hidden" id="$1');
    base.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(clean);
  }
  set(null);
  function divider(id, prop, vertical, initial, min, max) {
    const bar = $(id);
    let value;
    function resize(n) {
      value = Math.max(min, Math.min(max, Math.round(n)));
      document.documentElement.style.setProperty(prop, value + "%");
      bar.setAttribute("aria-valuenow", value);
    }
    function save() { studio.put(id, value); }
    bar.setAttribute("aria-valuemin", min);
    bar.setAttribute("aria-valuemax", max);
    bar.onpointerdown = (e) => bar.setPointerCapture(e.pointerId);
    bar.onpointermove = (e) => {
      if (!bar.hasPointerCapture(e.pointerId)) return;
      const b = bar.parentElement.getBoundingClientRect();
      resize(100 * (vertical ? (e.clientX - b.left) / b.width : (e.clientY - b.top) / b.height));
    };
    bar.onlostpointercapture = save;
    bar.ondblclick = () => { resize(initial); save(); };
    bar.onkeydown = (e) => {
      if (!e.key.startsWith("Arrow")) return;
      e.preventDefault();
      resize(value + (["ArrowLeft", "ArrowUp"].includes(e.key) ? -2 : 2));
      save();
    };
    resize(studio.get(id) || initial);
  }
  document.addEventListener("DOMContentLoaded", () => {
    divider("column-grip", "--left", true, 37, 32, 62);
    divider("row-grip", "--top", false, 58, 23, 83);
  });
  return {set, pause, stale(value) {
    if (value !== stale) {
      stale = value;
      for (const button of handles) button.disabled = stale;
      stop();
      layout();
    }
  }};
})();
