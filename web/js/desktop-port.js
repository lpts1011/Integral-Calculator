// Integral Calculator's own engine on this computer, behind serve.py. A port is
// used like the solver's Web Worker (solver-worker.js): the same messages, and
// terminate() stops the process and whatever it is calculating.
const KEEP_MS = 20_000;
const open = new Set();
let keeper = 0;

async function ask(path, body) {
  const reply = await fetch(`/desktop/${path}`, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body),
  });
  const answer = await reply.json();
  if (!reply.ok) throw new Error(answer.error || `The engine answered ${reply.status}.`);
  return answer;
}

// {available, reason}: whether this page can use the desktop engine.
export async function desktopState() {
  try {
    return await ask("state", {});
  } catch {
    // An offline copy, or another server.
    return {available: false, reason: "IntegralCanvas is not running."};
  }
}

const farewell = (id) => navigator.sendBeacon("/desktop/stop",
  new Blob([JSON.stringify({id})], {type: "application/json"}));

function keep(port) {
  open.add(port);
  // The server ends processes that no page asks for any more.
  keeper ||= setInterval(() => {
    const ids = [...open].map(({id}) => id).filter(Boolean);
    if (ids.length) ask("keep", {ids}).catch(() => {});
  }, KEEP_MS);
}

if (typeof window !== "undefined") {
  window.addEventListener("pagehide", (event) => {
    if (!event.persisted) for (const {id} of open) if (id) farewell(id);
  });
}

export class DesktopPort {
  id = null;
  #ended = false;
  onmessage = () => {};
  onerror = () => {};

  constructor() {
    this.started = this.#start();
  }

  async #start() {
    try {
      ({id: this.id} = await ask("start", {}));
      if (this.#ended) {
        farewell(this.id);
        return;
      }
      keep(this);
      const [labels, methods, engines] = await Promise.all(
        ["labels", "methods", "engines"].map((name) => this.#call(name, [])));
      this.#tell({type: "ready", labels, methods, engines});
    } catch (error) {
      this.#tell({type: "failed", id: "start", message: error.message});
      this.terminate();
    }
  }

  async #call(name, args) {
    const {value, error} = await ask("call", {id: this.id, name, args});
    if (error) throw new Error(error);
    return value;
  }

  #tell(data) {
    if (!this.#ended) this.onmessage({data});
  }

  async postMessage({id, name, args = []}) {
    await this.started;
    if (this.#ended) return;
    try {
      this.#tell({type: "reply", id, value: await this.#call(name, args)});
    } catch (error) {
      this.#tell({type: "failed", id, message: error.message});
    }
  }

  terminate() {
    if (this.#ended) return;
    this.#ended = true;
    open.delete(this);
    if (!open.size && keeper) {
      clearInterval(keeper);
      keeper = 0;
    }
    if (this.id) farewell(this.id);
  }
}
