// Shared helpers for the browser tests.
const {expect} = require("@playwright/test");

const ENGINE_START = {timeout: 120_000};

async function setField(page, id, ascii) {
  // Without options, MathLive changes the field but tells nobody.
  await page
    .locator(`#${id}`)
    .evaluate((field, value) => field.setValue(window.FieldText.show(value), {format: "latex"}), ascii);
}

// A field's ascii-math without spaces: MathLive writes "sin (x)" for \sin(x).
function fieldValue(page, id) {
  return page
    .locator(`#${id}`)
    .evaluate((field) => window.FieldText.read(field).replace(/\s+/g, ""));
}

async function fill(page, {lower = "", upper = "", func = "", parameters = ""}) {
  await setField(page, "lower", lower);
  await setField(page, "upper", upper);
  await setField(page, "function", func);
  await setField(page, "parameters", parameters);
}

async function waitReady(page) {
  await expect(page.locator("#status")).toHaveText("Ready", ENGINE_START);
}

// Clicks Calculate and waits until the calculation and the graph are done.
async function calculate(page) {
  await page.locator("#calculate").click();
  await expect(page.locator("body")).toHaveAttribute("data-busy", "false", ENGINE_START);
  await waitReady(page);
}

function snapshot(page, frame) {
  return page.locator(`#${frame}`).evaluate((element) => {
    const data = element.contentWindow.resultWorkspace.snapshot();
    return data ? JSON.parse(JSON.stringify(data)) : null;
  });
}

async function exactLatex(page) {
  const data = await snapshot(page, "summary");
  return data && data.model.exact && data.model.exact.latex;
}

// Records every Worker the page makes: whether it started or failed, the
// messages sent to it, the calls that failed in it, and whether it was stopped. Also records the status
// line's texts in order.
async function trackWorkers(page) {
  await page.addInitScript(() => {
    if (window.top !== window) return;
    window.__workers = [];
    window.__statuses = [];
    const Native = window.Worker;
    window.Worker = class TrackedWorker extends Native {
      constructor(url, options) {
        super(url, options);
        const record = {ready: false, failed: false, thrown: [], terminated: false, sent: []};
        const types = new Map();
        window.__workers.push(record);
        this.__record = record;
        this.__types = types;
        this.addEventListener("message", (event) => {
          const message = event.data || {};
          if (message.type === "ready") record.ready = true;
          if (message.type === "failed" && message.id === "init") record.failed = true;
          if (message.type === "failed" && message.id !== "init") {
            record.thrown.push(types.get(message.id));
          }
        });
      }

      postMessage(message, ...rest) {
        this.__record.sent.push(message && message.type);
        if (message && message.id !== undefined) this.__types.set(message.id, message.type);
        return super.postMessage(message, ...rest);
      }

      terminate() {
        this.__record.terminated = true;
        return super.terminate();
      }
    };
    document.addEventListener("DOMContentLoaded", () => {
      const status = document.getElementById("status");
      const note = () => window.__statuses.push(status.textContent);
      note();
      new MutationObserver(note).observe(status, {
        childList: true,
        characterData: true,
        subtree: true,
      });
    });
  });
}

function workers(page) {
  return page.evaluate(() => JSON.parse(JSON.stringify(window.__workers)));
}

function statuses(page) {
  return page.evaluate(() => window.__statuses.slice());
}

module.exports = {
  ENGINE_START,
  calculate,
  exactLatex,
  fieldValue,
  fill,
  setField,
  snapshot,
  statuses,
  trackWorkers,
  waitReady,
  workers,
};
