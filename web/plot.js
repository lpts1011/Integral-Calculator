"use strict";
window.plotView = (() => {
  const $ = (id) => document.getElementById(id);
  const area = $("plot-area"), graph = $("graph");
  const base = new Image();
  base.alt = "";
  base.hidden = true;
  area.prepend(base);
  let scale = 1, x = 0, y = 0, drag, source, tick, elapsed = 0, last = 0;
  function transform() {
    const limit = (size, offset) => Math.sign(offset) * Math.min(Math.abs(offset), size * (scale - 1) / 2);
    x = limit(area.clientWidth, x);
    y = limit(area.clientHeight, y);
    base.style.transform = graph.style.transform = "translate(" + x + "px," + y + "px) scale(" + scale + ")";
    area.classList.toggle("zoom", scale > 1);
  }
  $("plus").onclick = () => { scale = Math.min(8, scale * 1.3); transform(); };
  $("minus").onclick = () => { scale = Math.max(1, scale / 1.3); transform(); };
  $("home").onclick = () => { x = y = 0; scale = 1; transform(); stop(); };
  area.onpointerdown = (e) => {
    if (scale <= 1) return;
    e.preventDefault();
    drag = [e.clientX - x, e.clientY - y];
    area.setPointerCapture(e.pointerId);
  };
  area.onpointermove = (e) => {
    if (!drag) return;
    x = e.clientX - drag[0];
    y = e.clientY - drag[1];
    transform();
  };
  area.onlostpointercapture = () => drag = null;
  $("save").onclick = () => {
    const a = document.createElement("a");
    a.href = graph.src;
    a.download = "Integral.svg";
    a.click();
  };
  $("expand").onclick = () => {
    const full = document.body.classList.toggle("graph-only");
    $("expand").setAttribute("aria-pressed", String(full));
    $("expand").textContent = full ? "Restore columns" : "Graph only";
  };
  function pause() {
    cancelAnimationFrame(tick);
    tick = last = 0;
    $("play").textContent = elapsed ? "▶ Resume" : "▶ Animate";
  }
  function stop() {
    elapsed = 0;
    pause();
    graph.style.clipPath = "";
    base.hidden = true;
  }
  function animate(now) {
    elapsed += (last ? now - last : 0) * parseFloat($("speed").value);
    if (elapsed >= 5000) return stop();
    last = now;
    const cut = (100 - elapsed / 50) + "%";
    graph.style.clipPath = source.includes('data-reverse="true"')
      ? "inset(0 0 0 " + cut + ")" : "inset(0 " + cut + " 0 0)";
    tick = requestAnimationFrame(animate);
  }
  $("play").onclick = () => {
    if (tick) return pause();
    base.hidden = false;
    $("play").textContent = "Ⅱ Pause";
    tick = requestAnimationFrame(animate);
  };
  function set(svg) {
    $("home").onclick();
    source = svg;
    for (const id of ["home", "save", "plus", "minus"]) $(id).disabled = !svg;
    $("play").disabled = $("speed").disabled = !svg?.includes("integral-area-");
    base.removeAttribute("src");
    if ($("play").disabled) return;
    // Animate only the actual shaded regions; axes, curve and ticks stay fixed.
    const clean = svg.replace(/<g id="integral-area-/g, '<g visibility="hidden" id="integral-area-');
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
  return {set, pause};
})();
