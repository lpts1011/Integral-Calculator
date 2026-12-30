// The page without its server, and after an update.
const {spawn} = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const os = require("node:os");
const path = require("node:path");
const {expect, test} = require("@playwright/test");

const ROOT = path.resolve(__dirname, "../..");
const PORT = 8794;
const URL = `http://127.0.0.1:${PORT}/`;

test.use({serviceWorkers: "allow"});
test.setTimeout(60_000);
// Both use the same port, so one after the other.
test.describe.configure({mode: "default"});

let folder;
let server = null;

async function start() {
  server = spawn("python3", [path.join(folder, "serve.py"), "--port", String(PORT)],
    {stdio: "ignore", env: {...process.env, INTEGRAL_CALCULATOR_HOME: "/nowhere"}});
  await expect.poll(() => fetch(URL).then((reply) => reply.ok, () => false)).toBe(true);
}

async function stop() {
  if (!server || server.exitCode !== null) return;
  const ended = new Promise((done) => server.once("exit", done));
  server.kill();
  await ended;
  server = null;
}

// A copy of the project whose files the test may change. The large ones are links.
test.beforeEach(async () => {
  folder = fs.mkdtempSync(path.join(os.tmpdir(), "integral-canvas-"));
  for (const name of ["engine", "python"]) {
    fs.symlinkSync(path.join(ROOT, name), path.join(folder, name));
  }
  for (const name of ["serve.py", "desktop_engine.py"]) {
    fs.copyFileSync(path.join(ROOT, name), path.join(folder, name));
  }
  fs.mkdirSync(path.join(folder, "web"));
  for (const name of fs.readdirSync(path.join(ROOT, "web"))) {
    const [from, to] = [path.join(ROOT, "web", name), path.join(folder, "web", name)];
    if (["pyodide", "vendor"].includes(name)) {
      fs.mkdirSync(to);
      for (const file of fs.readdirSync(from)) {
        if (fs.statSync(path.join(from, file)).isDirectory()) {
          fs.cpSync(path.join(from, file), path.join(to, file), {recursive: true});
        } else fs.linkSync(path.join(from, file), path.join(to, file));
      }
    } else fs.cpSync(from, to, {recursive: true});
  }
  await start();
});
test.afterEach(async () => {
  await stop();
  fs.rmSync(folder, {recursive: true, force: true});
});

const ready = (page) =>
  expect(page.locator("body")).toHaveAttribute("data-engine", "ready", {timeout: 15_000});

// Opens the page and waits until its copy is complete.
async function openAndKeep(page) {
  await page.addInitScript(() => {
    navigator.serviceWorker.addEventListener("message", ({data}) => {
      if (data === "renewed") window.renewed = true;
    });
  });
  await page.goto(URL);
  await ready(page);
  await page.waitForFunction(() => window.renewed, null, {timeout: 30_000});
}

test("the page opens and solves without its server, even in place of another one", async ({page}) => {
  await openAndKeep(page);
  await page.locator("math-field").first().click();
  await page.keyboard.type("int");
  for (const text of ["0", "1", "x^2"]) {
    await page.keyboard.type(text);
    await page.keyboard.press("Tab");
  }
  await page.waitForTimeout(600);
  await stop();
  await page.reload();
  await ready(page);
  const answer = () => page.evaluate(() =>
    window.solver.state(window.sheet.lines[0].id)?.result?.model.exact.latex);
  await expect.poll(answer, {timeout: 20_000}).toBe("\\frac{1}{3}");
  // The same offline copy includes the Rust graph module.
  await expect.poll(() => page.evaluate(async () => {
    const {curvePath} = await import("/js/numerics.js");
    return !!curvePath(Math.sin, {from:-1, to:1, step:0.01, low:-1, high:1, yScale:60});
  })).toBe(true);
  // Something else now answers on the same port.
  const other = http.createServer((request, reply) => reply.end("something else"));
  await new Promise((done) => other.listen(PORT, "127.0.0.1", done));
  try {
    await page.goto(URL);
    await ready(page);
    await expect(page).toHaveTitle("IntegralCanvas");
  } finally {
    other.closeAllConnections();
    await new Promise((done) => other.close(done));
  }
});

test("an update is seen at once, and replaces the copy as a whole", async ({page}) => {
  await openAndKeep(page);
  const names = () => page.evaluate(() => caches.keys());
  const [before] = await names();
  const file = path.join(folder, "web/index.html");
  fs.writeFileSync(file, fs.readFileSync(file, "utf8").replace("Function Graph", "New Graph"));
  await openAndKeep(page);
  await expect(page.locator("#graph-title")).toHaveText("New Graph");
  const after = await names();
  expect(after).toHaveLength(1);
  expect(after[0]).not.toBe(before);
  await stop();
  await page.reload();
  await expect(page.locator("#graph-title")).toHaveText("New Graph");
  await ready(page);
});
