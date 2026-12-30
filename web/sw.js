// Offline support: the app shell and Pyodide's start-up files are cached when
// the service worker installs, every other same-origin GET (the scipy and
// matplotlib wheels, say) is cached on its first fetch, and everything is then
// served from the cache first.
//
// Two caches: the shell, named after the app version and a hash of the site's
// files, and Pyodide, named after the pinned Pyodide version. A release that
// keeps the pin keeps the Pyodide cache whole; a pin bump starts a new one, and
// the old one is deleted when the new service worker activates.
//
// The build fills in the placeholders below: the app version, a hash of the
// site's files, the list of those files (everything except pyodide/ and this
// script), and the Pyodide version. Any change to a file changes the hash and
// so this script, which makes returning visitors install the new version.
const VERSION = "__VERSION__";
const SHELL_HASH = "__SHELL_HASH__";
const CACHE = `integral-studio-${VERSION}-${SHELL_HASH}`;
const SHELL = __SHELL__;
const PYODIDE_VERSION = "__PYODIDE_VERSION__";
const PYODIDE_PREFIX = "integral-studio-pyodide-";
const PYODIDE_CACHE = `${PYODIDE_PREFIX}${PYODIDE_VERSION}`;
// FriCAS is large and not needed by everybody: it is cached when it is first fetched, and
// stays over releases that do not change it.
const FRICAS = "fricas/dist/";
const FRICAS_CACHE = "integral-studio-fricas-__FRICAS_HASH__";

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

function isPyodide(requestUrl) {
  return requestUrl.startsWith(url(PYODIDE));
}

// The core files keep their names from one Pyodide version to the next, so they
// are checked with the server (no-cache: a 304 reuses the HTTP cache's copy);
// the wheels have versioned names, so any copy is the right one.
function coreRequest(fileUrl) {
  const name = fileUrl.slice(url(PYODIDE).length);
  return PYODIDE_CORE.includes(name) ? new Request(fileUrl, {cache: "no-cache"}) : fileUrl;
}

// Core files plus the startup packages (and what they depend on), named by the lock file.
async function pyodideStartup(cache) {
  const lockUrl = url(`${PYODIDE}pyodide-lock.json`);
  const response = (await cache.match(lockUrl)) || (await fetch(coreRequest(lockUrl)));
  const lock = await response.json();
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

async function install() {
  // The shell must be this version's files, not the browser's HTTP cache.
  const shell = await caches.open(CACHE);
  await shell.addAll(SHELL.map((path) => new Request(url(path), {cache: "reload"})));
  // Pyodide's files never change under one pin: anything already cached is
  // kept, and the rest reuses what the page has just downloaded.
  const pyodide = await caches.open(PYODIDE_CACHE);
  const missing = [];
  for (const path of await pyodideStartup(pyodide)) {
    if (!(await pyodide.match(url(path)))) missing.push(coreRequest(url(path)));
  }
  await pyodide.addAll(missing);
}

self.addEventListener("install", (event) => {
  // The new version takes over at once; its caches hold everything it needs.
  event.waitUntil(install().then(() => self.skipWaiting()));
});

// Integral Calculator was at this address up to version 8. Other sites of the same
// origin have caches too, so only one that holds nothing else is deleted.
async function deleteCalculatorCaches() {
  for (const name of await caches.keys()) {
    if (!/^ic-(?:\d+\.\d+-[a-f0-9]{8}|pyodide-\d+\.\d+\.\d+)$/.test(name)) continue;
    const files = await (await caches.open(name)).keys();
    if (files.length && files.every((file) => file.url.startsWith(self.registration.scope))) {
      await caches.delete(name);
    }
  }
}

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        const kept = [CACHE, PYODIDE_CACHE, FRICAS_CACHE].includes(name);
        if (!name.startsWith("integral-studio-") || kept) continue;
        await caches.delete(name);
      }
      await deleteCalculatorCaches();
      await self.clients.claim();
    })()
  );
});

async function respond(request, event) {
  const cache = await caches.open(isPyodide(request.url) ? PYODIDE_CACHE
    : request.url.startsWith(url(FRICAS)) ? FRICAS_CACHE : CACHE);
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
