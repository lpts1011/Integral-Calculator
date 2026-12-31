import assert from "node:assert/strict";
import {test} from "node:test";
import {domainOf, endOf} from "../../canvas/js/domain.js";

test("an end can be a number, a fraction or a multiple of pi", () => {
  for (const [text, value] of [["3", 3], [" -1.5 ", -1.5], ["−2", -2], [".5", .5], ["1/2", .5],
    ["pi", Math.PI], ["-pi/2", -Math.PI / 2], ["2pi", 2 * Math.PI], ["2*π", 2 * Math.PI], ["3pi/4", .75 * Math.PI]]) {
    assert.equal(endOf(text), value, text);
  }
  for (const text of ["", "  ", undefined]) assert.equal(endOf(text), null);
  for (const text of ["a", "1e", "2+1", "-", "1/", "--1"]) assert.ok(Number.isNaN(endOf(text)), text);
});

test("empty boxes are open, and a mistake is explained and not used", () => {
  assert.deepEqual(domainOf(undefined), {domain: {x: [null, null], y: [null, null]}, problem: ""});
  assert.deepEqual(domainOf({x: ["-3", ""], y: ["0", "4"]}),
    {domain: {x: [-3, null], y: [0, 4]}, problem: ""});
  const turned = domainOf({x: ["3", "-3"], y: ["0", "4"]});
  assert.deepEqual(turned.domain, {x: [null, null], y: [0, 4]});
  assert.match(turned.problem, /for x must be the smaller/);
  assert.match(domainOf({x: ["", ""], y: ["q", "4"]}).problem, /for y must be numbers/);
  // Nor is an end that is no number at all.
  assert.match(domainOf({x: ["1/0", ""], y: ["", ""]}).problem, /for x/);
});
