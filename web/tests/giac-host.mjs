// The browser's Giac for Python tests and reference answers (python/tests/giac_host.py):
// one JSON [command, seconds] per line, one JSON answer per line.
import readline from "node:readline";
import {loadGiac} from "../giac/src/index.mjs";

const giac = await loadGiac();
for await (const line of readline.createInterface({input: process.stdin})) {
  const [command, seconds] = JSON.parse(line);
  let answer = null;
  try {
    giac.setTimeout(seconds);
    answer = giac.eval(command);
  } catch (error) {
    if (/interrupt|time/i.test(String(error?.message))) answer = "timed out";
  }
  process.stdout.write(`${JSON.stringify(answer)}\n`);
}
