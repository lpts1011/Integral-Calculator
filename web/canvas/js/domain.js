// The boxes under dy/dx = ...: where its slope field is drawn. An empty box means as
// far as the graph shows.
const AXES = ["x", "y"];
const PI = /^([-+]?)(\d+(?:\.\d+)?|\.\d+)?\*?(pi|π)?(?:\/(\d+(?:\.\d+)?))?$/i;

// A typed end: 3, -1.5, 1/2, pi, 2pi or -pi/2. null for an empty box, NaN for others.
export function endOf(text) {
  const plain = String(text ?? "").replace(/\s/g, "").replace(/−/g, "-");
  if (!plain) return null;
  const [, sign, number, pi, below] = PI.exec(plain) ?? [];
  if (!number && !pi) return NaN;
  return (sign === "-" ? -1 : 1) * Number(number ?? 1) * (pi ? Math.PI : 1) / Number(below ?? 1);
}

// {x: [low, high], y: [low, high]} from what was typed, with null for an empty box, and
// what is wrong with it. An axis with a mistake counts as empty.
export function domainOf(typed) {
  const domain = {x: [null, null], y: [null, null]};
  let problem = "";
  for (const axis of AXES) {
    const [low, high] = (typed?.[axis] ?? []).map(endOf);
    if ([low, high].some((end) => end !== null && end !== undefined && !Number.isFinite(end))) {
      problem ||= `The ends for ${axis} must be numbers, such as -3 or 2pi.`;
    } else if (low != null && high != null && low >= high) {
      problem ||= `The first number for ${axis} must be the smaller one.`;
    } else domain[axis] = [low ?? null, high ?? null];
  }
  return {domain, problem};
}

export class DomainBoxes {
  // onChange({x: [text, text], y: [text, text]}) when a box was changed.
  constructor(onChange) {
    this.element = document.createElement("div");
    this.element.className = "domain";
    this.element.hidden = true;
    this.boxes = {};
    for (const axis of AXES) {
      const row = document.createElement("div");
      const name = document.createElement("span");
      name.className = "axis";
      name.textContent = axis;
      this.boxes[axis] = ["Lowest", "Highest"].map((which) => {
        const box = document.createElement("input");
        box.type = "text";
        box.placeholder = "auto";
        box.autocomplete = "off";
        box.setAttribute("aria-label", `${which} ${axis} of the slope field`);
        box.title = "Empty: as far as the graph shows";
        box.addEventListener("keydown", (event) => { if (event.key === "Enter") box.blur(); });
        box.addEventListener("change", () => onChange(this.#typed()));
        return box;
      });
      const words = ["from", "to"].map((text) =>
        Object.assign(document.createElement("span"), {textContent: text}));
      row.append(name, words[0], this.boxes[axis][0], words[1], this.boxes[axis][1]);
      this.element.append(row);
    }
    this.note = document.createElement("div");
    this.note.className = "problem";
    this.element.append(this.note);
  }

  #typed() {
    return Object.fromEntries(AXES.map((axis) => [axis, this.boxes[axis].map(({value}) => value.trim())]));
  }

  show(visible, typed) {
    this.element.hidden = !visible;
    for (const axis of AXES) {
      this.boxes[axis].forEach((box, i) => {
        if (document.activeElement !== box) box.value = typed?.[axis]?.[i] ?? "";
      });
    }
    this.note.textContent = domainOf(typed).problem;
  }
}
