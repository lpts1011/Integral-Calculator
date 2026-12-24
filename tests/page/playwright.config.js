// Browser tests. The server is the one the owner uses, on its own port.
const {defineConfig, devices} = require("@playwright/test");

const PORT = 8792;
// BROWSER=webkit runs the same tests in the engine of Safari.
const BROWSER = process.env.BROWSER || "chromium";

module.exports = defineConfig({
  testDir: ".",
  testMatch: "*.spec.js",
  timeout: 20_000,
  expect: {timeout: 3_000},
  fullyParallel: true,
  // More at once take the processor from the test of smooth dragging.
  workers: BROWSER === "webkit" ? 2 : 4,
  reporter: [["list"]],
  use: {
    ...devices[BROWSER === "webkit" ? "Desktop Safari" : "Desktop Chrome"],
    baseURL: `http://127.0.0.1:${PORT}/`,
    viewport: {width: 1440, height: 900},
    // Keeping the offline copy would slow every test down; offline.spec.js allows it.
    serviceWorkers: "block",
    trace: "retain-on-failure",
  },
  // One server without Integral Calculator, so that the engine in the browser is
  // tested, and one with it, for native.spec.js.
  webServer: [
    {
      command: `python3 ../../serve.py --port ${PORT}`,
      port: PORT,
      reuseExistingServer: false,
      env: {INTEGRAL_CALCULATOR_HOME: "/nowhere"},
    },
    {command: `python3 ../../serve.py --port ${PORT + 6}`, port: PORT + 6, reuseExistingServer: false},
  ],
});
