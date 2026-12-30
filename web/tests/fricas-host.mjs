// The browser's FriCAS for Python tests and reference answers (python/tests/fricas_host.py):
// one JSON [line, seconds] per line, one JSON answer per line.
import readline from "node:readline";
import {loadFricas} from "../fricas/index.mjs";

let fricas = await loadFricas();
for await (const text of readline.createInterface({input: process.stdin})) {
  const answer = fricas.evaluate(...JSON.parse(text));
  process.stdout.write(`${JSON.stringify(answer)}\n`);
  if (fricas.spent) fricas = await loadFricas();
}
