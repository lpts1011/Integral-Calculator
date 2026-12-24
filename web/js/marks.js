// Special points on the graph: a square with its coordinates in a small box.
import {decimal, numberText} from "./number.js";

const SIZE = 9;
const BOX = {height: 19, padding: 5, away: 8};
const FONT = '13px "Courier New", Courier, monospace';

// A coordinate to about a fiftieth of a pixel.
export function coordinate(value, scale) {
  const step = 10 ** Math.floor(Math.log10(1 / (50 * scale)));
  if (Math.abs(value) >= 1e6 || (step < 1e-9 && Math.abs(value) < 1e-4)) return numberText(value, 6);
  return decimal(value, step).replace("-", "−");
}

const overlap = (a, b) => a.x < b.x + b.width && b.x < a.x + a.width
  && a.y < b.y + b.height && b.y < a.y + a.height;

// Draws marks {x, y, text} given in pixels. Boxes that would cover each other or
// a mark are left out, except that of the mark `chosen`.
export function drawMarks(c, marks, color, chosen, {width, height}) {
  c.font = FONT;
  const squares = marks.map(({x, y}) => (
    {x: x - SIZE / 2, y: y - SIZE / 2, width: SIZE, height: SIZE}));
  const boxes = [];
  const order = [...marks].sort((a, b) => (b === chosen) - (a === chosen));
  for (const mark of order) {
    const wide = Math.ceil(c.measureText(mark.text).width) + 2 * BOX.padding;
    const {x, y} = mark;
    const above = y - BOX.away - BOX.height;
    const beside = y - BOX.height / 2;
    const box = [
      [x + BOX.away, above], [x - BOX.away - wide, above],
      [x + BOX.away, y + BOX.away], [x - BOX.away - wide, y + BOX.away],
      [x + BOX.away + 3, beside], [x - BOX.away - 3 - wide, beside],
    ].map(([left, top]) => (
      {x: Math.round(left), y: Math.round(top), width: wide, height: BOX.height, text: mark.text}
    )).find((item) => item.x >= 0 && item.y >= 0
      && item.x + item.width <= width && item.y + item.height <= height
      && ![...squares, ...boxes].some((other) => overlap(item, other)));
    if (box) boxes.push(box);
    else if (mark === chosen) {
      boxes.push({
        x: Math.round(Math.min(width - wide, Math.max(0, x + BOX.away))),
        y: Math.round(Math.max(0, above)), width: wide, height: BOX.height, text: mark.text});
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
  for (const {x, y, width: wide, height: tall, text} of boxes) {
    c.fillStyle = "#000";
    c.fillRect(x, y, wide, tall);
    c.fillStyle = "#ffffe1";
    c.fillRect(x + 1, y + 1, wide - 2, tall - 2);
    c.fillStyle = "#000";
    c.fillText(text, x + BOX.padding, y + tall / 2 + 1);
  }
}
