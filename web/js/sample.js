// A fixed picture of the finished screen, to judge its look. Nothing here is
// calculated. Stage 3 removes this file.
const f = (x) => x * Math.sin(x);
const A = 2;
const circle = Array.from({length: 181}, (_, i) => {
  const t = (i * Math.PI) / 90;
  return [3 * Math.cos(t), 3 * Math.sin(t)];
});

const LINES = [
  "f\\left(x\\right)=x\\sin\\left(x\\right)",
  "\\int_0^{\\pi}f\\left(x\\right)\\,dx",
  "a=2",
  "y=a\\cos\\left(\\frac{x}{2}\\right)",
  "x^2+y^2=9",
];

const STEPS = {
  title: "\\int_0^{\\pi}x\\sin\\left(x\\right)\\,dx=\\pi",
  steps: [
    {
      title: "Integrate by parts",
      why: "x becomes simpler when differentiated, and sin(x) is easy to integrate.",
      latex: "u=x,\\quad dv=\\sin\\left(x\\right)\\,dx\\quad\\Rightarrow\\quad du=dx,\\quad v=-\\cos\\left(x\\right)",
    },
    {
      title: "Apply the formula",
      latex: "\\int x\\sin\\left(x\\right)\\,dx=-x\\cos\\left(x\\right)+\\int\\cos\\left(x\\right)\\,dx",
    },
    {
      title: "Integrate cos(x)",
      why: "This is a standard integral.",
      latex: "F\\left(x\\right)=-x\\cos\\left(x\\right)+\\sin\\left(x\\right)",
    },
    {
      title: "Put in the limits",
      latex: "F\\left(\\pi\\right)-F\\left(0\\right)=\\pi-0=\\pi",
    },
  ],
};

export function showSample({sheet, graph, list, steps}) {
  sheet.edit(sheet.lines[0].id, LINES[0]);
  for (const latex of LINES.slice(1)) sheet.edit(sheet.add().id, latex);
  const ids = sheet.lines.map((line) => line.id);
  ids.forEach((id, i) => {
    list.content(id).querySelector("math-field").value = LINES[i];
  });
  list.setAnswer(ids[1], "=\\pi\\approx 3.14159");
  list.setGraphed(ids[2], false);
  const slider = document.createElement("div");
  slider.className = "sample-slider";
  slider.innerHTML = '<span>−5</span><input type="range" min="-5" max="5" value="2" step="0.1" aria-label="Sample slider"><span>5</span>';
  slider.style.cssText = "display:flex;align-items:center;gap:6px";
  list.content(ids[2]).append(slider);

  const colors = sheet.lines.map((line) => line.color);
  const curves = new Map([
    [ids[0], {color: colors[0], fn: f}],
    [ids[1], {color: colors[1], fn: f, area: [0, Math.PI]}],
    [ids[3], {color: colors[3], fn: (x) => A * Math.cos(x / 2)}],
    [ids[4], {color: colors[4], path: circle}],
  ]);
  const draw = () => graph.setCurves(
    sheet.lines.filter((line) => !line.hidden && curves.has(line.id)).map((line) => curves.get(line.id)));
  sheet.subscribe(draw);
  draw();
  sheet.select(ids[1]);
  steps.show(STEPS);

  document.getElementById("status").textContent = "Sample";
  const label = document.createElement("div");
  label.id = "sample-label";
  label.textContent = "Sample: fixed content to show the look";
  document.querySelector("#graph .view").append(label);
}
