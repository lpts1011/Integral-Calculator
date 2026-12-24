import assert from "node:assert/strict";
import {test} from "node:test";
import {readFileSync} from "node:fs";
import {runInThisContext} from "node:vm";

// A plain script, because it stands before the site's compute.js.
runInThisContext(readFileSync(new URL("../canvas_port.js", import.meta.url), "utf8"));
const open = globalThis.integralStudioPort;

function host(t, fail = false) {
  const state = {calls:[], timers:0, stops:0};
  t.mock.method(globalThis, "setInterval", () => ++state.timers);
  t.mock.method(globalThis, "clearInterval", () => --state.timers);
  const before = Object.getOwnPropertyDescriptor(globalThis, "navigator");
  Object.defineProperty(globalThis, "navigator", {configurable:true, value:{
    sendBeacon() { state.stops++; return true; },
  }});
  t.after(() => {
    if (before) Object.defineProperty(globalThis, "navigator", before);
    else delete globalThis.navigator;
  });
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (url === "/desktop/call") {
      state.calls.push(JSON.parse(options.body).name);
      if (fail) throw new Error("startup failed");
    }
    return {ok:true, json:async () => ({id:"worker"})};
  });
  return state;
}

test("cancel before startup discards queued calls and stops the late worker once", async t => {
  const state = host(t);
  const port = open();
  const queued = port.postMessage({id:1,name:"solve"});
  port.terminate();
  await queued;
  port.terminate();
  await port.postMessage({id:2,name:"solve"});
  assert.deepEqual(state, {calls:[],timers:0,stops:1});
});

test("only live workers share a keepalive and it restarts when needed", async t => {
  const state = host(t);
  const a = open(), b = open();
  await Promise.all([a.started,b.started]);
  assert.equal(state.timers,1);
  a.terminate();
  assert.equal(state.timers,1);
  b.terminate();
  assert.equal(state.timers,0);
  const c = open();
  await c.started;
  assert.equal(state.timers,1);
  c.terminate();
  assert.equal(state.stops,3);
  assert.equal(state.timers,0);
});

test("failed initialisation releases the worker and pending requests", async t => {
  const state = host(t,true);
  const port = open();
  const messages = [];
  port.onmessage = ({data}) => messages.push(data.type);
  await port.postMessage({id:1,name:"solve"});
  assert.deepEqual(messages,["failed"]);
  assert.ok(!state.calls.includes("solve"));
  assert.equal(state.stops,1);
  assert.equal(state.timers,0);
});
