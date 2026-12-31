// Parity: every case gives the web the same answer as the desktop engine.
// The desktop answers and the cases come from web/parity_expected.py (global setup).
const fs = require("node:fs");
const path = require("node:path");
const {isDeepStrictEqual} = require("node:util");
const {test, expect} = require("@playwright/test");

const {calculate, fill, snapshot, waitReady} = require("./helpers");

const web = path.resolve(__dirname, "..");
// {"cases": [...], "expected": {label: {exact, result}}}, written by parity_expected.py.
const {cases, expected} = JSON.parse(
  fs.readFileSync(path.join(__dirname, ".parity-expected.json"), "utf8")
);
// {label: reason}: a case whose exact attempt may time out on the web. Empty by default.
const allowed = JSON.parse(fs.readFileSync(path.join(web, "parity_allowed_fallbacks.json"), "utf8"));
for (const [label, reason] of Object.entries(allowed)) {
  if (typeof reason !== "string" || !reason.trim()) {
    throw new Error(`parity_allowed_fallbacks.json: "${label}" needs a reason`);
  }
}
// Cases whose true value is 0: the numerical result is rounding noise, which
// differs between CPython and Pyodide, so it is checked against the stated error.
const zeroWithin = new Set(["\u222b\u2080^\u03c0 sin(20x) dx  \u00b7  Adaptive Simpson"]);
const MAX_ZERO_BAND = 1e-6;
const FOUND_BY = ["rules_note", "recognized_note", "giac_note", "fricas_note"];

const NUMBER = /^(?:\\approx|=)\s+(-?[0-9.]+)(?:\s*\\cdot\s*10\^\{(-?[0-9]+)\})?/;

function number(result) {
  const match = result && result.latex && NUMBER.exec(result.latex);
  return match ? Number(`${match[1]}e${match[2] || 0}`) : null;
}

// The error estimate printed after the value, as in \pm 4.68 \cdot 10^{-10}, or 0.
function band(result) {
  const match = /\\pm\s*([0-9.]+)(?:\s*\\cdot\s*10\^\{(-?[0-9]+)\})?/.exec((result && result.latex) || "");
  return match ? Number(`${match[1]}e${match[2] || 0}`) : 0;
}

function sameDigits(a, b) {
  return Number(a.toPrecision(10)) === Number(b.toPrecision(10));
}

const rows = [];
test.afterAll(() => {
  fs.mkdirSync(path.join(__dirname, "test-results"), {recursive: true});
  fs.writeFileSync(path.join(__dirname, "test-results", "parity-rows.json"), JSON.stringify(rows, null, 2));
});

test.describe.serial("parity", () => {
  let page;
  test.beforeAll(async ({browser}) => {
    page = await browser.newPage();
    await page.goto("./");
    await waitReady(page);
    // The method list sits in the collapsed More options, as a visitor finds it.
    await page.locator("#more-options").click();
  });
  test.afterAll(() => page.close());

  for (const item of cases) {
    test(item.label, async () => {
      const want = expected[item.label];
      expect(want.error, "the desktop gives an answer").toBeUndefined();
      await fill(page, {
        lower: item.lower,
        upper: item.upper,
        func: item.function,
        parameters: item.parameters,
      });
      const method = item.method || "Auto";
      await page.selectOption("#method", method);
      await expect(page.locator("#method")).toHaveValue(method);
      const began = Date.now();
      await calculate(page);
      const seconds = (Date.now() - began) / 1000;
      await expect(page.locator("#error")).toBeHidden();
      const {model} = await snapshot(page, "summary");
      rows.push({label: item.label, want, got: {exact: model.exact, result: model.result}, seconds});

      expect(want.exact).toBeDefined();
      expect(model.exact).toBeDefined();
      // The value must be the same; which engine found it first may differ. On a slow computer
      // SymPy can run out of its two seconds, and another way finds the same value.
      for (const exact of [model.exact, want.exact]) {
        if (FOUND_BY.includes(exact.note_key)) delete exact.note_key;
      }
      if (!isDeepStrictEqual(model.exact, want.exact)) {
        // Only a listed timeout fallback may lose the exact answer.
        expect(Object.keys(allowed), "allowed fallback").toContain(item.label);
        expect(model.exact).toEqual({text_key: "not_available"});
      } else {
        expect(model.exact).toEqual(want.exact);
      }

      const a = number(want.result);
      const b = number(model.result);
      if (a === null) {
        expect(model.result.latex ?? null).toBe(want.result.latex ?? null);
        expect(model.result.text_key ?? null).toBe(want.result.text_key ?? null);
        expect(model.result.text ?? null).toBe(want.result.text ?? null);
      } else {
        expect(b, "numeric result").not.toBeNull();
        if (zeroWithin.has(item.label)) {
          const limit = band(want.result);
          expect(limit, "stated error").toBeGreaterThan(0);
          expect(limit, "stated error is small").toBeLessThanOrEqual(MAX_ZERO_BAND);
          expect(Math.abs(a), "desktop within its error").toBeLessThanOrEqual(limit);
          expect(Math.abs(b), "web within the error").toBeLessThanOrEqual(limit);
        } else {
          expect(sameDigits(a, b), `${a} vs ${b}`).toBe(true);
        }
      }
    });
  }
});
