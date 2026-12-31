// The Canvas page on its own, as the Mac app shows it: with the engine in the browser,
// and with that of this computer for native.spec.js and parity.spec.js.
//
//     cd web/tests && npx playwright test -c canvas
const path = require("node:path");
const {defineConfig, devices} = require("@playwright/test");

const PYTHON = process.env.PYTHON || "python3";
// Needs the packages of the desktop engine.
const DESKTOP_PYTHON = process.env.DESKTOP_PYTHON || PYTHON;
const PORT = 8792;
// BROWSER=webkit runs the same tests in the engine of Safari.
const BROWSER = process.env.BROWSER || "chromium";

// GitHub's computers are slower and have fewer cores.
const SLOW = require("./slow.js");

// Without the packages of the desktop engine only the first project can run.
const BROWSER_ONLY = Boolean(process.env.CANVAS_BROWSER_ONLY);

module.exports = defineConfig({
  testDir: ".",
  testMatch: "*.spec.js",
  timeout: 20_000 * SLOW,
  expect: {timeout: 3_000 * SLOW},
  fullyParallel: true,
  // More at once take the processor from the test of smooth dragging.
  workers: BROWSER === "webkit" || SLOW > 1 ? 2 : 4,
  reporter: [["list"]],
  use: {
    ...devices[BROWSER === "webkit" ? "Desktop Safari" : "Desktop Chrome"],
    baseURL: `http://127.0.0.1:${PORT}/canvas/`,
    viewport: {width: 1440, height: 900},
    serviceWorkers: "block",
    trace: "retain-on-failure",
  },
  grepInvert: BROWSER_ONLY ? /engine of Integral Calculator/ : undefined,
  projects: [
    {name: "browser", testIgnore: /native|parity/},
    {
      name: "desktop",
      testMatch: /native|parity/,
      use: {baseURL: `http://127.0.0.1:${PORT + 6}/canvas/`},
    },
  ].slice(0, BROWSER_ONLY ? 1 : 2),
  webServer: [
    {
      command: `"${PYTHON}" ../build.py --out ../dist && "${PYTHON}" serve.py --port ${PORT}`,
      cwd: path.resolve(__dirname, ".."),
      port: PORT,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: `"${DESKTOP_PYTHON}" canvas_server.py ${PORT + 6}`,
      cwd: path.resolve(__dirname, "../../../desktop"),
      port: PORT + 6,
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ].slice(0, BROWSER_ONLY ? 1 : 2),
});
