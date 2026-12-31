// Browser tests for the built site. globalSetup builds web/dist with the
// local Pyodide cache; serve.py serves it on port 8765.
const {defineConfig, devices} = require("@playwright/test");

const PYTHON = process.env.PYTHON || "python3";
const PORT = 8765;

module.exports = defineConfig({
  testDir: ".",
  testMatch: "*.spec.js",
  testIgnore: "canvas/**",
  globalSetup: require.resolve("./global-setup.js"),
  // Each test starts Pyodide (twice, with the spare worker), so allow time.
  timeout: 180_000,
  expect: {timeout: 60_000},
  // One at a time: each test runs two Pyodide workers.
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}/`,
    trace: "retain-on-failure",
    // Specs intercept requests with routes, which a service worker would bypass;
    // offline.spec.js turns it back on.
    serviceWorkers: "block",
  },
  projects: [{name: "chromium", use: {...devices["Desktop Chrome"]}}],
  webServer: {
    command: `${PYTHON} serve.py --port ${PORT}`,
    port: PORT,
    reuseExistingServer: !process.env.CI,
    timeout: 300_000,
    stdout: "ignore",
    stderr: "pipe",
  },
});
