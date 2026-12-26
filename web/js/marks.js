// Special points on the graph: a square with its coordinates in a small box, exact
// ones above the numbers.
import {decimal, numberText} from "./number.js";

const SIZE = 9;
const BOX = {height: 19, line: 16, padding: 5, away: 8};
const FONT = '13px "Courier New", Courier, monospace';

// A coordinate to about a fiftieth of a pixel.
export function coordinate(value, scale) {
  const step = 10 ** Math.floor(Math.log10(1 / (50 * scale)));
  if (Math.abs(value) >= 1e6 || (step < 1e-9 && Math.abs(value) < 1e-4)) return numberText(value, 6);
  return decimal(value, step).replace("-", "−");
}

// Courier New has no ∛ and ∜; those of other fonts cover the digits beside them. So
// the small number is drawn by itself, above the start of √.
const ROOTS = {"∛": "3", "∜": "4"};
const SMALL = 'bold 9px "Courier New", Courier, monospace';

// Goes through a line: draw(text, x) for each piece, with its font. Gives the width.
function pieces(c, line, draw = () => {}) {
  let x = 0;
  for (const part of line.split(/([∛∜])/).filter(Boolean)) {
    const index = ROOTS[part];
    if (index) {
      // A gap, or 2∛2 would look like 2³√2.
      if (x) x += 4;
      c.font = SMALL;
      draw(index, x, -4);
      x += 3;
      c.font = FONT;
    }
    draw(index ? "√" : part, x, 0);
    x += c.measureText(index ? "√" : part).width;
  }
  return x;
}

const overlap = (a, b) => a.x < b.x + b.width && b.x < a.x + a.width
  && a.y < b.y + b.height && b.y < a.y + a.height;

// The places for a box with these lines, the best first.
function places(c, {x, y}, lines) {
  const width = Math.ceil(Math.max(...lines.map((line) => pieces(c, line)))) + 2 * BOX.padding;
  const height = BOX.height + (lines.length - 1) * BOX.line;
  const [above, below] = [y - BOX.away - height, y + BOX.away];
  const [right, left] = [x + BOX.away, x - BOX.away - width];
  return [
    [right, above], [left, above], [right, below], [left, below],
    [right + 3, y - height / 2], [left - 3, y - height / 2],
  ].map(([across, down]) => ({x: Math.round(across), y: Math.round(down), width, height, lines}));
}

// Draws marks {x, y, text, exact} given in pixels. Boxes that would cover each other
// or a mark are left out, except that of the mark `chosen`. Where there is no room
// for two lines, the exact one is enough.
export function drawMarks(c, marks, color, chosen, {width, height}) {
  c.font = FONT;
  const squares = marks.map(({x, y}) => (
    {x: x - SIZE / 2, y: y - SIZE / 2, width: SIZE, height: SIZE}));
  const boxes = [];
  const order = [...marks].sort((a, b) => (b === chosen) - (a === chosen));
  for (const mark of order) {
    const both = mark.exact ? [[mark.exact, `≈ ${mark.text}`], [mark.exact]] : [[mark.text]];
    const wanted = both.map((lines) => places(c, mark, lines));
    const box = wanted.flat().find((item) => item.x >= 0 && item.y >= 0
      && item.x + item.width <= width && item.y + item.height <= height
      && ![...squares, ...boxes].some((other) => overlap(item, other)));
    if (box) boxes.push(box);
    else if (mark === chosen) {
      const [first] = wanted[0];
      boxes.push({
        ...first,
        x: Math.round(Math.min(width - first.width, Math.max(0, first.x))),
        y: Math.max(0, first.y)});
    }
  }
  for (const {x, y} of marks) {
    const [left, top] = [Math.round(x - SIZE / 2), Math.round(y - SIZE / 2)];
    c.fillStyle = "#000";
    c.fillRect(left - 1, top - 1, SIZE + 2, SIZE + 2);
    c.fillStyle = "#fff";
    c.fillRect(left, top, SIZE, SIZE);
    c.fillStyle = color;
    c.fillRect(left + 2, top + 2, SIZE - 4, SIZE - 4);
  }
  c.textAlign = "left";
  c.textBaseline = "middle";
  for (const {x, y, width: wide, height: tall, lines} of boxes) {
    c.fillStyle = "#000";
    c.fillRect(x, y, wide, tall);
    c.fillStyle = "#ffffe1";
    c.fillRect(x + 1, y + 1, wide - 2, tall - 2);
    c.fillStyle = "#000";
    lines.forEach((line, i) =>
      pieces(c, line, (text, right, down) => c.fillText(
        text, x + BOX.padding + right, y + BOX.height / 2 + 1 + i * BOX.line + down)));
  }
}
