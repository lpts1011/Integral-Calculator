// The slider under a line such as a = 2: its range, its steps, and the row itself.
import {decimal} from "./number.js";

const STEPS = 200;
const USUAL = 10;
const LARGEST = 1e12;

// 1, 2 or 5 times a power of ten, at least as large as `size`.
function roundUp(size) {
  const power = 10 ** Math.floor(Math.log10(size) + 1e-9);
  return [1, 2, 5, 10].find((item) => item * power >= size * (1 - 1e-9)) * power;
}

// [lowest, highest] for a value; `range` is what the user has typed, if anything.
export function rangeFor(value, range) {
  if (range) return [Math.min(range[0], value), Math.max(range[1], value)];
  const end = Math.abs(value) <= USUAL ? USUAL : roundUp(2 * Math.abs(value));
  return [-end, end];
}

export function stepFor([low, high]) {
  return roundUp((high - low) / STEPS);
}

export class Slider {
  #range = [-USUAL, USUAL];
  #value = 0;
  #moving = false;

  // onMove(text) with each new value, onDone() when it is let go, and
  // onRange([low, high]) when an end is typed.
  // With a letter, its value stands in front.
  constructor({onMove, onDone, onRange, letter = ""}) {
    this.element = document.createElement("div");
    this.element.className = "slider";
    this.element.hidden = true;
    const input = (type) => {
      const element = document.createElement("input");
      element.type = type;
      return element;
    };
    this.ends = [input("text"), input("text")];
    this.thumb = input("range");
    this.letter = letter;
    this.label = document.createElement("span");
    this.label.hidden = !letter;
    this.element.append(this.label, this.ends[0], this.thumb, this.ends[1]);

    const done = () => {
      if (!this.#moving) return;
      this.#moving = false;
      onDone();
    };
    const move = (text) => {
      this.#moving = true;
      this.#value = Number(text);
      onMove(text);
    };
    this.thumb.addEventListener("input", () =>
      move(decimal(Number(this.thumb.value), stepFor(this.#range))));
    // "change" is not sent when the thumb is back where it started.
    for (const type of ["change", "pointerup", "pointercancel", "keyup", "blur"]) {
      this.thumb.addEventListener(type, done);
    }
    this.ends.forEach((end, index) => {
      end.addEventListener("keydown", (event) => { if (event.key === "Enter") end.blur(); });
      end.addEventListener("change", () => {
        const range = [...this.#range];
        range[index] = Number(end.value.trim().replace("−", "-") || NaN);
        const good = range[0] < range[1] && range.every((item) => Math.abs(item) <= LARGEST);
        if (!good) {
          this.#write();
          return;
        }
        const kept = Math.min(range[1], Math.max(range[0], this.#value));
        const outside = kept !== this.#value;
        onRange(range);
        if (outside) {
          move(String(kept));
          done();
        }
      });
    });
  }

  // name and value of the line; a null value hides the slider.
  show(name, value, range) {
    this.element.hidden = value === null;
    this.label.textContent = `${this.letter} = ${String(value).replace("-", "−")}`;
    if (value === null || this.#moving) return;
    this.#value = value;
    this.#range = rangeFor(value, range);
    const {thumb, ends} = this;
    [thumb.min, thumb.max] = this.#range;
    thumb.step = stepFor(this.#range);
    thumb.value = value;
    thumb.setAttribute("aria-label", `Value of ${name}`);
    ends[0].setAttribute("aria-label", `Lowest value of ${name}`);
    ends[1].setAttribute("aria-label", `Highest value of ${name}`);
    this.#write(true);
  }

  #write(preserveFocus = false) {
    this.ends.forEach((end, index) => {
      // A delayed solver refresh can arrive between typing and Enter.
      if (preserveFocus && end === document.activeElement) return;
      end.value = String(this.#range[index]);
    });
  }
}
