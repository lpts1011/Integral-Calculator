"use strict";
globalThis.plotTools = (() => {
  const decimal = n => Number(n.toPrecision(14)).toLocaleString("en-US",
    {useGrouping:false, maximumSignificantDigits:14});
  function piText(quarters) {
    const factor = quarters % 4 === 0 ? 4 : quarters % 2 === 0 ? 2 : 1;
    const n = Math.abs(quarters) / factor, d = 4 / factor;
    return (quarters < 0 ? "-" : "") + (n === 1 ? "" : n + "*") + "pi" + (d === 1 ? "" : "/" + d);
  }

  // Same half-percent window as the desktop's interactive_values.snap_text.
  function snap(value, span, opposite) {
    span = Math.abs(span);
    if (!span || !Number.isFinite(span)) return {value, text:decimal(value)};
    const step = 10 ** Math.floor(Math.log10(span / 5));
    const integer = Math.round(value), round = Math.round(value / step) * step;
    const candidates = [{value:integer, text:String(integer)}, {value:round, text:decimal(round)}];
    const quarters = Math.round(value / (Math.PI / 4));
    if (quarters && Number.isSafeInteger(quarters)) {
      candidates.push({value:quarters * (Math.PI / 4), text:piText(quarters)});
    }
    if (Number.isFinite(opposite)) candidates.push({value:-opposite, text:decimal(-opposite), mirror:true});
    const distance = item => Math.abs(item.value - value);
    const nearest = candidates.reduce((a, b) => distance(b) < distance(a) ? b : a);
    if (distance(nearest) <= 0.005 * span) return nearest;
    const unit = 10 ** Math.min(Math.floor(Math.log10(Math.abs(value))) - 2, Math.floor(Math.log10(span / 200)));
    const text = decimal(Math.round(value / unit) * unit);
    return {value:Number(text), text};
  }

  function areaAt({positions, sums}, x) {
    let i = 0, j = positions.length - 1;
    const forward = positions[j] > positions[0];
    while (j - i > 1) {
      const k = (i + j) >> 1;
      if ((positions[k] <= x) === forward) i = k;
      else j = k;
    }
    const t = Math.max(0, Math.min(1, (x - positions[i]) / (positions[j] - positions[i])));
    return sums[i] + t * (sums[j] - sums[i]);
  }

  // Draw the worker's numeric samples on the same axes while a slider is moving.
  function drawCurve(ctx, rect, {domain, limits, ys}, letter) {
    const [left, top, width, height] = rect;
    const [a, b] = domain;
    const values = ys.filter(Number.isFinite);
    const min = Math.min(0, ...values), max = Math.max(0, ...values);
    const pad = (max - min || 1) * 0.06;
    const x = n => left + width * ((n - a) / (b - a));
    const y = n => top + height * ((max + pad - n) / (max - min + 2 * pad));
    const short = (n, span) => {
      if (Math.abs(n) < span * 1e-4) return "0";
      const text = String(Number(n.toPrecision(4)));
      return text.length > 7 ? n.toExponential(1) : text;
    };
    ctx.lineWidth = 1;
    ctx.textAlign = "center";
    ctx.font = Math.max(10, Math.min(14, width / 38)) + "px monospace";
    ctx.strokeStyle = "#d5d5d5";
    ctx.fillStyle = "#333";
    const start = Math.min(...limits), end = Math.max(...limits);
    for (let i = 0; i <= 4; i++) {
      const h = start + (end - start) * i / 4, v = min + (max - min) * i / 4;
      ctx.beginPath();
      ctx.moveTo(x(h), top);
      ctx.lineTo(x(h), top + height);
      ctx.moveTo(left, y(v));
      ctx.lineTo(left + width, y(v));
      ctx.stroke();
      ctx.fillText(short(h, end - start), x(h), top + height + 14, width / 5);
      ctx.textAlign = "right";
      ctx.fillText(short(v, max - min), left - 5, y(v) + 4, Math.max(10, left - 8));
      ctx.textAlign = "center";
    }
    ctx.fillText("Function Graph · f(" + letter + ")", left + width / 2, top - 6);
    ctx.strokeStyle = "#444";
    ctx.strokeRect(left, top, width, height);
    ctx.setLineDash([4, 3]);
    ctx.beginPath();
    ctx.moveTo(left, y(0));
    ctx.lineTo(left + width, y(0));
    for (const bound of limits) {
      ctx.moveTo(x(bound), top);
      ctx.lineTo(x(bound), top + height);
    }
    ctx.stroke();
    ctx.setLineDash([]);
    const curve = new Path2D(), fills = [new Path2D(), new Path2D()];
    let previous = null;
    for (let i = 0; i < ys.length; i++) {
      const value = ys[i];
      if (!Number.isFinite(value)) { previous = null; continue; }
      const u = left + width * i / (ys.length - 1), v = y(value);
      if (previous && Math.abs(previous.y - v) < 0.85 * height) {
        curve.lineTo(u, v);
        if (previous.x >= x(start) - 1e-6 && u <= x(end) + 1e-6) {
          const path = fills[value >= 0 ? 1 : 0];
          path.moveTo(previous.x, y(0));
          path.lineTo(previous.x, previous.y);
          path.lineTo(u, v);
          path.lineTo(u, y(0));
          path.closePath();
        }
      } else curve.moveTo(u, v);
      previous = {x:u, y:v};
    }
    ctx.fillStyle = "#a0000032";
    ctx.fill(fills[0]);
    ctx.fillStyle = "#00800032";
    ctx.fill(fills[1]);
    ctx.lineWidth = 1.6;
    ctx.strokeStyle = "navy";
    ctx.stroke(curve);
  }
  // Fractions within the axes, measured from the lower left. Keep each
  // anchor stationary until an edge of the original plot is reached.
  function zoomRange([lo, hi], [left, right], factor, anchor = 0.5) {
    const width = Math.min(hi - lo, Math.max((hi - lo) / 64, (right - left) / factor));
    if (width >= hi - lo) return [lo, hi];
    const start = Math.max(lo, Math.min(hi - width, left + anchor * (right - left - width)));
    return [start, start + width];
  }

  function sampleAt({xs, ys}, x) {
    let i = 0, j = xs.length - 1;
    if (j < 1 || x < xs[i] || x > xs[j]) return NaN;
    while (j - i > 1) {
      const mid = (i + j) >> 1;
      if (xs[mid] <= x) i = mid;
      else j = mid;
    }
    if (x === xs[i]) return ys[i] ?? NaN;
    if (x === xs[j]) return ys[j] ?? NaN;
    if (!Number.isFinite(ys[i]) || !Number.isFinite(ys[j])) return NaN;
    return ys[i] + (x - xs[i]) / (xs[j] - xs[i]) * (ys[j] - ys[i]);
  }

  return {snap, areaAt, drawCurve, zoomRange, sampleAt};
})();
