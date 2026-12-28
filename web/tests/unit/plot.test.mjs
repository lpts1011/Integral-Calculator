import assert from "node:assert/strict";
import {test} from "node:test";
import "../../plot-tools.js";

const {snap, areaAt} = globalThis.plotTools;

test("dragged values snap to integers, quarter turns and opposite bounds", () => {
  assert.equal(snap(1.992, 3).text, "2");
  assert.equal(snap(1.571, 1.2 * Math.PI).text, "pi/2");
  assert.equal(snap(-2.354, 4).text, "-3*pi/4");
  assert.equal(snap(Math.PI * 2, 4).text, "2*pi");
  assert.equal(snap(1.415, 4, -Math.sqrt(2)).mirror, true);
  assert.equal(snap(1.58, 0.1).text, "1.58");
  assert.equal(snap(100.543, 1).value, 100.543);
});

test("nonuniform running totals work in both directions and stop at the endpoints", () => {
  assert.equal(areaAt({positions:[0,0.25,1],sums:[0,1,2]},0.25), 1);
  const reverse = {positions:[1,0.25,0],sums:[0,-1,-2]};
  assert.equal(areaAt(reverse,0.25), -1);
  assert.equal(areaAt(reverse,0.125), -1.5);
  assert.equal(areaAt(reverse,-2), -2);
});

test("zoom preserves the pointed value and clamps to the original range", () => {
  const {zoomRange} = globalThis.plotTools;
  assert.deepEqual(zoomRange([0,8],[0,8],2,0.25),[1,5]);
  assert.deepEqual(zoomRange([0,8],[1,5],0.5,0.25),[0,8]);
  assert.deepEqual(zoomRange([0,8],[-2,2],1),[0,4]);
  assert.deepEqual(zoomRange([0,8],[0,8],1000,0),[0,0.125]);
});

test("cursor follows the adaptive samples without interpolating across a pole", () => {
  const {sampleAt} = globalThis.plotTools;
  const curve = {xs:[-1,0,0.25,1],ys:[-1,null,4,1]};
  assert.equal(sampleAt(curve,0.5),3);
  assert.equal(sampleAt(curve,-1),-1);
  for (const x of [-2,-0.1,0,0.1,2]) assert.ok(Number.isNaN(sampleAt(curve,x)));
});
