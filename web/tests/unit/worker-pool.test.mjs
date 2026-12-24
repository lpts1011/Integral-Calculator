import assert from "node:assert/strict";
import {test} from "node:test";
import {WorkerPool, StoppedError} from "../../canvas/js/worker-pool.js";

test("failed Canvas startup releases both attempts and discards late work", async t => {
  const workers = [];
  const previous = globalThis.Worker;
  t.after(() => {
    if (previous) globalThis.Worker = previous;
    else delete globalThis.Worker;
  });
  globalThis.Worker = class {
    stops = 0;
    constructor() {
      workers.push(this);
      queueMicrotask(() => this.onmessage({data:{type:"failed",id:"start",message:"offline"}}));
    }
    terminate() { this.stops++; }
    postMessage() { assert.fail("sent work after termination"); }
  };
  const pool = new WorkerPool();
  await assert.rejects(pool.whenReady(), /offline/);
  await assert.rejects(pool.active.call("solve"), StoppedError);
  assert.deepEqual(workers.map(w=>w.stops),[1,1]);
});
