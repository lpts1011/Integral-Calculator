// Lets the page open when the server is not running. The server always comes
// first, so an updated file is never missed; the copy kept here is the fallback.
//
// The copy is renewed as a whole: files.json (made by serve.py) names every file
// with a tag that changes with it. A new copy is used only once it is complete,
// which it is when it holds files.json itself.
const PREFIX = "integral-canvas-";
const LIST = "files.json";
const SERVER = "IntegralCanvas";

const address = (path) => new URL(path === "index.html" ? "./" : path, self.registration.scope).href;

async function completeCopy() {
  for (const name of await caches.keys()) {
    if (!name.startsWith(PREFIX)) continue;
    const copy = await caches.open(name);
    const list = await copy.match(address(LIST));
    if (list) return {name, copy, files: await list.json()};
  }
  return null;
}

async function hash(text) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(bytes).slice(0, 8)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function renew() {
  const answer = await fetch(address(LIST), {cache: "no-store"});
  if (!answer.ok || !isOurs(answer)) return;
  const text = await answer.text();
  const files = JSON.parse(text);
  const name = PREFIX + await hash(text);
  const old = await completeCopy();
  if (old?.name !== name) {
    const copy = await caches.open(name);
    for (const [path, tag] of Object.entries(files)) {
      const same = old?.files[path] === tag && await old.copy.match(address(path));
      const file = same || await fetch(address(path), {cache: "no-store"});
      if (!file.ok) throw new Error(`${path}: ${file.status}`);
      await copy.put(address(path), file);
    }
    await copy.put(address(LIST), new Response(text));
  }
  for (const other of await caches.keys()) {
    if (other.startsWith(PREFIX) && other !== name) await caches.delete(other);
  }
}

// Another program may be using the port.
const isOurs = (response) => (response.headers.get("Server") || "").startsWith(SERVER);

async function answer(request) {
  let response = null;
  try {
    response = await fetch(request);
    if (isOurs(response)) return response;
  } catch {
    // The server is not running.
  }
  const {origin, pathname} = new URL(request.url);
  const kept = await (await completeCopy())?.copy.match(origin + pathname);
  return kept || response || Response.error();
}

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));
self.addEventListener("message", (event) => {
  if (event.data !== "renew") return;
  // Without the server there is nothing to renew.
  event.waitUntil(renew().then(
    () => event.source?.postMessage("renewed"), (error) => console.warn("Offline copy:", error)));
});
self.addEventListener("fetch", (event) => {
  const {request} = event;
  if (request.method === "GET" && new URL(request.url).origin === self.location.origin) {
    event.respondWith(answer(request));
  }
});
