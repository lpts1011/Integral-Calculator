// Parity: every case gives the web the same answer as the desktop engine.
// The desktop answers come from web/parity_expected.py (global setup).
const fs = require("node:fs");
const path = require("node:path");
const {test, expect} = require("@playwright/test");

const {calculate, fill, snapshot, waitReady} = require("./helpers");

const web = path.resolve(__dirname, "..");
const expected = JSON.parse(fs.readFileSync(path.join(__dirname, ".parity-expected.json"), "utf8"));
const allowed = JSON.parse(fs.readFileSync(path.join(web, "parity_allowed_fallbacks.json"), "utf8"));
// CASES, as the Python side lists them.
const cases = JSON.parse(
  require("node:child_process").execFileSync(
    process.env.PARITY_PYTHON ||
      path.join(process.env.HOME || "", ".venvs/integral-calculator/bin/python"),
    [
      "-c",
      "import json, sys; sys.path.insert(0, sys.argv[1]); " +
        "from web_parity_cases import CASES; print(json.dumps(CASES))",
      path.join(web, "..", "python"),
    ],
    {encoding: "utf8"}
  )
);

// MathLive reads "pi", "inf" and "e" as symbols, so cases are typed as calculator text.
const NUMBER = /^\\approx\s+(-?[0-9.]+(?:e[+-]?[0-9]+)?)/;

function number(result) {
  const match = result && result.latex && NUMBER.exec(result.latex);
  return match ? Number(match[1]) : null;
}

// The error estimate the desktop printed after the value, or 0.
function band(result) {
  const match = /\\pm\s*([0-9.]+(?:e[+-]?[0-9]+)?)/.exec((result && result.latex) || "");
  return match ? Number(match[1]) : 0;
}

function sameDigits(a, b, limit) {
  // A true value of 0 comes back as rounding noise (1e-13), which differs
  // between CPython and Pyodide. Both are then zero within the stated error.
  if (limit > 0 && Math.abs(a) <= limit && Math.abs(b) <= limit) return true;
  if (a === b) return true;
  return Number(a.toPrecision(10)) === Number(b.toPrecision(10)) || Math.abs(a - b) <= 1e-10 * Math.max(Math.abs(a), Math.abs(b));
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
      // The method list sits in the collapsed More options, so set it directly.
      await page.locator("#method").evaluate((select, value) => {
        select.value = value;
        select.dispatchEvent(new Event("change", {bubbles: true}));
      }, item.method || "Auto");
      const began = Date.now();
      await calculate(page);
      const seconds = (Date.now() - began) / 1000;
      await expect(page.locator("#error")).toBeHidden();
      const {model} = await snapshot(page, "summary");
      rows.push({label: item.label, want, got: {exact: model.exact, result: model.result}, seconds});

      const exactOk = JSON.stringify(model.exact) === JSON.stringify(want.exact);
      if (!exactOk) {
        // Only a listed timeout fallback may lose the exact answer.
        expect(Object.keys(allowed), "allowed fallback").toContain(item.label);
        expect(model.exact).toEqual({text_key: "not_available"});
      }

      const a = number(want.result);
      const b = number(model.result);
      if (a === null) {
        expect(model.result.latex ?? null).toBe(want.result.latex ?? null);
        expect(model.result.text_key ?? null).toBe(want.result.text_key ?? null);
        expect(model.result.text ?? null).toBe(want.result.text ?? null);
      } else {
        expect(b, "numeric result").not.toBeNull();
        expect(sameDigits(a, b, band(want.result)), `${a} vs ${b}`).toBe(true);
      }
    });
  }
});
