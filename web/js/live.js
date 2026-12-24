// What the page does alone while a slider or a limit is dragged.
import {integrate} from "./quadrature.js";

// The lines that change when line `id` changes, itself included. `results` is
// a map of what the line reader found.
export function dependents(results, id) {
  const found = new Set([id]);
  const names = new Set([results.get(id)?.name].filter(Boolean));
  for (let size = 0; size !== found.size;) {
    size = found.size;
    for (const line of results.values()) {
      if (found.has(line.id) || !line.uses?.some((name) => names.has(name))) continue;
      found.add(line.id);
      if (line.name) names.add(line.name);
    }
  }
  return found;
}

// The id of the slider that a limit stands for, as in ∫ from 0 to a.
export function sliderOf(results, limit) {
  const name = /^U\.(\w+)$/.exec(limit)?.[1];
  return name ? [...results.values()].find((line) => line.name === name && line.slider)?.id : undefined;
}

// The number of an integral now, or null when there is none to rely on.
export function liveNumber(compiled, id) {
  const limits = compiled.limits.get(id);
  const fn = compiled.curves.get(id);
  return limits && fn ? integrate(fn, ...limits) : null;
}
