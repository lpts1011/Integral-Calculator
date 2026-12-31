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
  const selection = document.createElement("div"), dot = document.createElement("span");
  selection.id = "zoom-selection";
  dot.id = "curve-point";
  selection.hidden = dot.hidden = true;
  area.append(selection, dot);
  let region, boxing = false, views = [], current = 0;
  const handles = ["lower", "upper"].map((id, i) => {
    const button = document.createElement("button");
    button.id = "drag-" + id;
    button.className = "limit";
    button.title = "Drag " + id + " limit or use the arrow keys";
    button.setAttribute("aria-label", "Move " + id + " limit");
    button.dataset.label = i ? "b" : "a";
    button.onclick = () => {
      if (button.classList.contains("outside") && !locked()) focusBound(i);
    };
    button.onkeydown = (event) => {
      if (!["ArrowLeft", "ArrowRight"].includes(event.key) || locked() || drag) return;
      event.preventDefault();
      const [a, b] = data.limits;
      const step = Math.abs(b - a) / (event.shiftKey ? 10 : 100);
      const next = data.limits[i] + (event.key === "ArrowLeft" ? -step : step);
      changeLimit(id, snapped(i, next));
    };
    area.append(button);
    return button;
  });
  let original, resample, zoom = 1, view, zoomTimer, revision = 0, previewing = false;
  let pan, drag, tick, elapsed = 0, last = 0;
  let data, total, variable, changeLimit, box, at, stale = false;
  const finite = () => data?.limits?.every(Number.isFinite) && data.limits[0] !== data.limits[1];
  const locked = () => !box || !data || stale || document.body.dataset.busy === "true" || tick;
  const format = n => Number(n.toPrecision(7)).toString();
  const snapped = (i, n) => plotTools.snap(n, data.domain[1] - data.domain[0], data.limits[1 - i]);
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
    if (!data || !w || !h || previewing) return;
    // The graph is a 6.4 × 4 inch figure fitted into the pane with object-fit: contain.
    const width = Math.min(w, h * 1.6), height = width / 1.6;
    const [left, bottom, rw, rh] = data.rect;
    box = {
      left: (w - width) / 2 + left * width,
      top: (h - height) / 2 + (1 - bottom - rh) * height,
      bottom: (h - height) / 2 + (1 - bottom) * height,
      dx: width * rw / (data.domain[1] - data.domain[0]),
      dy: height * rh / (data.range[1] - data.range[0]),
    };
    if (finite()) handles.forEach((el, i) => {
      const bound = data.limits[i];
      const off = bound < data.domain[0] || bound > data.domain[1];
      el.hidden = false;
      el.classList.toggle("outside", off);
      const side = i ? "upper" : "lower";
      el.title = off ? "Show " + side + " limit" : "Drag " + side + " limit or use the arrow keys";
      el.setAttribute("aria-label", (off ? "Show " : "Move ") + side + " limit");
      const letter = i ? "b" : "a";
      el.dataset.label = !off ? letter : bound < data.domain[0] ? "‹" + letter : letter + "›";
      position(el, clamp(bound, ...data.domain));
    });
    if (drag) drawPreview();
    else if (at != null) reveal(at);
  }
  new ResizeObserver(layout).observe(area);
  const image = svg => "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
  function display(next) {
    data = next;
    if (finite()) {
      const clean = data.svg.replace(/<g id="(integral-area-|rule-|bound-)/g, '<g visibility="hidden" id="$1');
      base.src = image(clean);
    }
    graph.style.transform = "";
    graph.src = image(data.svg);
    area.classList.toggle("zoom", zoom > 1);
    hint();
    layout();
  }
  function invalidate() {
    revision++;
    clearTimeout(zoomTimer);
    graph.style.transform = "";
    area.removeAttribute("aria-busy");
  }
  function fullView() { return [...original.domain, ...original.range]; }
  function updateNavigation() {
    const busy = !original || stale || area.hasAttribute("aria-busy");
    $("view-back").disabled = busy || current <= 0;
    $("view-next").disabled = busy || current >= views.length - 1;
    $("save").disabled = busy;
  }
  function remember(index) {
    if (index != null) current = index;
    else if (!views[current] || view.some((n,i) => n !== views[current][i])) {
      views.splice(current + 1);
      views.push(view);
      if (views.length > 40) views.shift();
      current = views.length - 1;
    }
    updateNavigation();
  }
  function home(index) {
    invalidate();
    stop();
    zoom = 1;
    if (!original) return;
    view = fullView();
    display(original);
    remember(index);
  }
  function redraw(index) {
    invalidate();
    zoom = Math.max((original.domain[1] - original.domain[0]) / (view[1]-view[0]),
      (original.range[1] - original.range[0]) / (view[3]-view[2]));
    if (zoom <= 1.000001) return home(index);
    const id = revision;
    area.setAttribute("aria-busy", "true");
    updateNavigation();
    zoomTimer = setTimeout(async () => {
      try {
        const next = await resample(view);
        if (id !== revision) return;
        if (!next?.svg) throw new Error("Empty plot");
        display(next);
        remember(index);
      } catch {
        if (id === revision) {
          home();
          studio.notice("Could not redraw this view. The original graph is shown.");
        }
      } finally {
        if (id === revision) {
          area.removeAttribute("aria-busy");
          updateNavigation();
        }
      }
    }, 120);
  }
  function revisit(index) {
    if (!views[index] || locked()) return;
    stop();
    view = views[index];
    redraw(index);
  }
  function resizeView(factor, x = 0.5, y = 0.5) {
    if (locked() || drag || pan || region) return;
    stop();
    view = [...plotTools.zoomRange(original.domain, view.slice(0,2), factor, x),
      ...plotTools.zoomRange(original.range, view.slice(2), factor, y)];
    redraw();
  }
  function focusBound(i) {
    const bound = original.limits[i];
    const half = (view[1] - view[0]) / 2;
    stop();
    view = [...plotTools.zoomRange(original.domain, [bound-half, bound+half], 1), ...view.slice(2)];
    redraw();
  }
  function fractions(e) {
    const rect = area.getBoundingClientRect();
    return [(e.clientX - rect.left - box.left) / (box.dx * (data.domain[1]-data.domain[0])),
      (box.bottom - e.clientY + rect.top) / (box.bottom-box.top)];
  }
  function inside(point) { return point.every(t => t >= 0 && t <= 1); }
  function setBox(active) {
    boxing = active;
    region = null;
    selection.hidden = true;
    $("box-zoom").setAttribute("aria-pressed", String(active));
    area.classList.toggle("boxing", active);
    hint();
  }
  function hint() {
    dot.hidden = true;
    readout.hidden = !data;
    readout.textContent = stale ? "Recalculate to update the graph." :
      boxing ? "Drag a rectangle to zoom in. Esc cancels." :
      zoom > 1 ? "Drag to pan. Double-click for the full graph." :
      finite() ? "Drag a or b to change a limit." : "Move over the graph to inspect the curve.";
  }
  function inspect(e) {
    if (!inside(fractions(e))) return hint();
    const x = world(e), y = plotTools.sampleAt(data, x);
    readout.textContent = variable + " = " + format(x) + "    f(" + variable + ") ≈ " +
      (Number.isFinite(y) ? format(y) : "—");
    dot.hidden = !Number.isFinite(y) || y < data.range[0] || y > data.range[1];
    if (!dot.hidden) {
      dot.style.left = px(x) + "px";
      dot.style.top = py(y) + "px";
    }
  }
  $("plus").onclick = () => resizeView(1.15);
  $("minus").onclick = () => resizeView(1 / 1.15);
  $("home").onclick = () => home();
  $("view-back").onclick = () => revisit(current-1);
  $("view-next").onclick = () => revisit(current+1);
  $("box-zoom").onclick = () => {
    const active = !boxing;
    stop();
    setBox(active);
  };
  area.ondblclick = e => {
    if (!locked() && !handles.includes(e.target)) home();
  };
  area.addEventListener("wheel", e => {
    if (locked() || drag || region || pan || !e.deltaY) return;
    const point = fractions(e);
    if (!inside(point)) return;
    e.preventDefault();
    const pixels = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? area.clientHeight : 1);
    resizeView(Math.exp(-pixels * (e.ctrlKey ? 0.01 : 0.0015)), ...point);
  }, {passive:false});
  // As in Canvas, a PNG: it opens everywhere. At twice the size, so that it stays sharp.
  $("save").onclick = async () => {
    const picture = new Image();
    picture.src = graph.src;
    await picture.decode();
    const canvas = document.createElement("canvas");
    canvas.width = 2 * picture.naturalWidth;
    canvas.height = 2 * picture.naturalHeight;
    const context = canvas.getContext("2d");
    context.fillStyle = "white";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(picture, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "Integral graph.png";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
    });
  };
  $("expand").onclick = () => {
    const full = document.body.classList.toggle("graph-only");
    $("expand").setAttribute("aria-pressed", String(full));
    $("expand").textContent = full ? "Restore columns" : "Graph only";
  };

  // Integrate the piecewise linear curve in the SVG. Never bridge a gap or
  // substitute a sampled estimate for the engine's final answer.
  function signedArea(a, b, ctx) {
    const {xs, ys} = ctx ? data : original;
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
  function drawingContext() {
    const ratio = window.devicePixelRatio || 1;
    const width = Math.round(area.clientWidth * ratio), height = Math.round(area.clientHeight * ratio);
    if (preview.width !== width) preview.width = width;
    if (preview.height !== height) preview.height = height;
    const ctx = preview.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, area.clientWidth, area.clientHeight);
    return ctx;
  }
  function showParameter(curve, label) {
    if (!original || !box || !stale) return;
    if (!curve) {
      stop();
      layout();
      readout.textContent = label + "    Preview unavailable";
      return;
    }
    invalidate();
    stop();
    previewing = true;
    const ctx = drawingContext();
    const rect = [box.left, box.top, box.dx * (data.domain[1] - data.domain[0]), box.bottom - box.top];
    plotTools.drawCurve(ctx, rect, curve, variable);
    graph.style.visibility = "hidden";
    preview.hidden = false;
    for (const handle of handles) handle.hidden = true;
    readout.hidden = false;
    readout.textContent = label + "    Area ≈ " + (Number.isFinite(curve.area) ? format(curve.area) : "—");
  }
  function drawPreview() {
    const limits = data.limits.slice();
    limits[drag.index] = drag.value;
    position(handles[drag.index], drag.value);
    const ctx = drawingContext();
    ctx.beginPath();
    ctx.rect(box.left, box.top, box.dx * (data.domain[1] - data.domain[0]), box.bottom - box.top);
    ctx.save();
    ctx.clip();
    let value = signedArea(...limits, ctx);
    if (data !== original) value = signedArea(...limits);
    if (original.sweep && limits.every(n => n >= Math.min(...original.limits) && n <= Math.max(...original.limits))) {
      value = plotTools.areaAt(original.sweep, limits[1]) - plotTools.areaAt(original.sweep, limits[0]);
    }
    ctx.restore();
    preview.hidden = base.hidden = false;
    graph.style.visibility = "hidden";
    const label = i => drag.index === i && drag.choice ? drag.choice.text : format(limits[i]);
    readout.textContent = "a = " + label(0) + "    b = " + label(1) +
      "    Area ≈ " + (Number.isFinite(value) ? format(value) : "—");
  }
  function cancelDrag() {
    if (!drag) return;
    drag = null;
    stop();
    layout();
  }
  function rectangle(e) {
    const [x,y] = fractions(e).map(t => clamp(t,0,1));
    const left = Math.min(x,region.x), right = Math.max(x,region.x);
    const bottom = Math.min(y,region.y), top = Math.max(y,region.y);
    const w = box.dx * (data.domain[1]-data.domain[0]), h = box.bottom-box.top;
    const width = w*(right-left), height = h*(top-bottom);
    Object.assign(selection.style, {left:box.left+w*left+"px", top:box.bottom-h*top+"px",
      width:width+"px", height:height+"px"});
    selection.hidden = false;
    if (width < 6 || height < 6) return null;
    const selected = (limits, range, lo, hi) => {
      const at = t => range[0]+t*(range[1]-range[0]);
      return plotTools.zoomRange(limits, [at(lo),at(hi)], 1);
    };
    return [...selected(original.domain, data.domain, left, right),
      ...selected(original.range, data.range, bottom, top)];
  }
  area.onpointerdown = e => {
    if (e.button !== 0 || region || drag || pan || locked() || area.hasAttribute("aria-busy")) return;
    const index = handles.indexOf(e.target);
    if (boxing || e.shiftKey) {
      const [x,y] = fractions(e);
      if (!inside([x,y])) return;
      stop();
      setBox(true);
      region = {x,y};
    } else if (index !== -1 && finite()) {
      if (handles[index].classList.contains("outside")) return;
      stop();
      drag = {index, value: data.limits[index], start: e.clientX};
    } else if (zoom > 1) {
      stop();
      pan = {x:e.clientX, y:e.clientY};
    } else return;
    e.preventDefault();
    area.setPointerCapture(e.pointerId);
  };
  area.onpointermove = e => {
    if (region && area.hasPointerCapture(e.pointerId)) {
      rectangle(e);
    } else if (drag && area.hasPointerCapture(e.pointerId)) {
      const raw = data.limits[drag.index] + (e.clientX - drag.start) / box.dx;
      drag.choice = snapped(drag.index, clamp(raw, ...data.domain));
      drag.value = drag.choice.value;
      drawPreview();
    } else if (pan && area.hasPointerCapture(e.pointerId)) {
      const dx = -(e.clientX - pan.x) / box.dx, dy = (e.clientY - pan.y) / box.dy;
      pan.dx = clamp(dx, original.domain[0] - view[0], original.domain[1] - view[1]);
      pan.dy = clamp(dy, original.range[0] - view[2], original.range[1] - view[3]);
      graph.style.transform = "translate(" + (-pan.dx * box.dx) + "px," + (pan.dy * box.dy) + "px)";
    } else if (!tick && elapsed === 5000 && !drag) {
      reveal(clamp(world(e), Math.min(...data.limits), Math.max(...data.limits)));
    } else if (!locked() && !elapsed && !boxing && !pan && !drag && !area.hasAttribute("aria-busy")) {
      inspect(e);
    }
  };
  area.onpointerup = e => {
    if (!area.hasPointerCapture(e.pointerId)) return;
    if (region) {
      const target = rectangle(e);
      setBox(false);
      if (target) {
        view = target;
        redraw();
      }
      return;
    }
    if (pan && (pan.dx || pan.dy)) {
      view = view.map((n, i) => n + (i < 2 ? pan.dx : pan.dy));
      pan = null;
      redraw();
      return;
    }
    if (!drag) return;
    const {index, value, start, choice} = drag;
    cancelDrag();
    if (Math.abs(e.clientX - start) >= 2 && !locked() && value !== data.limits[index] && Number.isFinite(value)) {
      changeLimit(index ? "upper" : "lower", choice);
    }
  };
  area.onlostpointercapture = () => {
    graph.style.transform = "";
    if (region) setBox(false);
    pan = null;
    cancelDrag();
  };
  area.onpointerleave = () => {
    if (elapsed === 5000) reveal(data.limits[1]);
    else if (data && !elapsed && !drag && !previewing && !stale) hint();
  };
  addEventListener("keydown", e => {
    if (e.key === "Escape" && boxing) { e.stopImmediatePropagation(); setBox(false); }
    if (e.key === "Escape" && drag) { e.stopImmediatePropagation(); cancelDrag(); }
  }, true);

  function reveal(value) {
    at = value;
    const [a, b] = data.limits;
    const cut = clamp(px(value), 0, area.clientWidth);
    graph.style.clipPath = b < a ? "inset(0 0 0 " + cut + "px)" :
      "inset(0 " + (area.clientWidth - cut) + "px 0 0)";
    base.hidden = cursor.hidden = false;
    position(cursor, value);
    const sum = value === b ? total : data.sweep ? plotTools.areaAt(data.sweep, value) : signedArea(a, value);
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
    previewing = false;
    elapsed = 0;
    at = drag = pan = null;
    pause();
    graph.style.clipPath = graph.style.visibility = "";
    base.hidden = preview.hidden = cursor.hidden = true;
    setBox(false);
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
    setBox(false);
    if (zoom > 1 || area.hasAttribute("aria-busy")) home();
    if (elapsed === 5000) stop();
    $("play").textContent = "Ⅱ Pause";
    tick = requestAnimationFrame(animate);
  };
  function controls() {
    updateNavigation();
    for (const id of ["home", "box-zoom", "plus", "minus"]) $(id).disabled = !original || stale;
    for (const handle of handles) handle.disabled = stale;
    $("play").disabled = $("speed").disabled = !original?.playable || stale;
  }
  function set(next, answer, letter, commit, render) {
    invalidate();
    stop();
    box = null;
    data = original = next;
    views = [];
    current = 0;
    total = answer;
    variable = letter;
    changeLimit = commit;
    resample = render;
    for (const handle of handles) handle.hidden = !finite();
    readout.hidden = !finite();
    base.removeAttribute("src");
    area.classList.remove("zoom");
    if (data) {
      const estimate = finite() && !data.sweep ? signedArea(...data.limits) : NaN;
      data.playable = finite() && Number.isFinite(total) && (Boolean(data.sweep) ||
        (Number.isFinite(estimate) && Math.abs(estimate - total) <= 0.001 * Math.max(1, Math.abs(total))));
      home();
    }
    controls();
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
  return {set, pause, showParameter, endPreview() {
    if (previewing) home();
  }, stale(value) {
    if (value !== stale) {
      stale = value;
      controls();
      if (original) home();
      else stop();
    }
  }};
})();
