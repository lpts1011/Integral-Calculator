// Offline support: the app shell and Pyodide's start-up files are cached when
// the service worker installs, every other same-origin GET (the scipy and
// matplotlib wheels, say) is cached on its first fetch, and everything is then
// served from the cache first.
//
// The build fills in the placeholders below: the app version, a hash of the
// site's files, and the list of those files (everything except pyodide/ and
// this script). Any change to a file changes the hash and so this script,
// which makes returning visitors install the new version.
const VERSION = "__VERSION__";
const SHELL_HASH = "__SHELL_HASH__";
const CACHE = `ic-${VERSION}-${SHELL_HASH}`;
const SHELL = __SHELL__;

// Pyodide's own files, and the packages the worker loads before "ready".
const PYODIDE = "pyodide/";
const PYODIDE_CORE = [
  "pyodide.mjs",
  "pyodide.js",
  "pyodide.asm.mjs",
  "pyodide.asm.wasm",
  "python_stdlib.zip",
  "pyodide-lock.json",
];
const STARTUP_PACKAGES = ["numpy", "mpmath"];

function url(path) {
  return new URL(path, self.registration.scope).href;
}

// Core files plus the startup packages (and what they depend on), named by the lock file.
async function pyodideStartup() {
  const lock = await (
    await fetch(url(`${PYODIDE}pyodide-lock.json`), {cache: "reload"})
  ).json();
  const names = new Set();
  const visit = (name) => {
    const entry = lock.packages[name];
    if (!entry || names.has(entry.file_name)) return;
    names.add(entry.file_name);
    (entry.depends || []).forEach(visit);
  };
  STARTUP_PACKAGES.forEach(visit);
  return [...PYODIDE_CORE, ...names].map((file) => `${PYODIDE}${file}`);
}

// A new version starts with the Pyodide wheels an older version already holds,
// so a release does not make everyone download them again. Only versioned files
// (the wheels) are inherited: the core files keep their names from one Pyodide
// version to the next and are always fetched fresh.
async function inheritPyodide(cache) {
  for (const name of await caches.keys()) {
    if (!name.startsWith("ic-") || name === CACHE) continue;
    const old = await caches.open(name);
    for (const request of await old.keys()) {
      if (!request.url.startsWith(url(PYODIDE)) || (await cache.match(request))) continue;
      if (PYODIDE_CORE.includes(request.url.slice(url(PYODIDE).length))) continue;
      const response = await old.match(request);
      if (response) await cache.put(request, response);
    }
  }
}

async function install() {
  const cache = await caches.open(CACHE);
  await inheritPyodide(cache);
  const wanted = [...SHELL, ...(await pyodideStartup())];
  // reload: the files must be this version's, not the browser's HTTP cache.
  const missing = [];
  for (const path of wanted) {
    const request = new Request(url(path), {cache: "reload"});
    if (path.startsWith(PYODIDE) && !PYODIDE_CORE.some((core) => path === PYODIDE + core)) {
      if (await cache.match(request)) continue;
    }
    missing.push(request);
  }
  await cache.addAll(missing);
}

self.addEventListener("install", (event) => {
  // The new version takes over at once; its cache holds everything it needs.
  event.waitUntil(install().then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        if (name.startsWith("ic-") && name !== CACHE) await caches.delete(name);
      }
      await self.clients.claim();
    })()
  );
});

async function respond(request, event) {
  const cache = await caches.open(CACHE);
  // Query strings (the tests' ?exactLimit=1) do not name another file.
  const hit = await cache.match(request, {ignoreSearch: true});
  if (hit) return hit;
  const response = await fetch(request);
  if (response.status === 200 && response.type === "basic") {
    event.waitUntil(cache.put(request, response.clone()));
  }
  return response;
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || !request.url.startsWith(self.registration.scope)) return;
  // Range requests (media) get a 206 the cache cannot store; leave them alone.
  if (request.headers.has("range")) return;
  event.respondWith(respond(request, event));
});
