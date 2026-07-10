// Retire the worker at the previous address. Existing tabs can finish a calculation
// and save their inputs before their controllerchange handler reloads the page.
const destination = "https://lpts1011.github.io/Integral-Calculator-Web/";
self.addEventListener("install", (event) => event.waitUntil(self.skipWaiting()));
self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    await self.clients.claim();
    for (const name of await caches.keys()) {
      if (!/^ic-(?:\d+\.\d+-[a-f0-9]{8}|pyodide-\d+\.\d+\.\d+)$/.test(name)) continue;
      const files = await (await caches.open(name)).keys();
      if (files.every((file) => file.url.startsWith(self.registration.scope))) {
        await caches.delete(name);
      }
    }
    await self.registration.unregister();
  })());
});
self.addEventListener("fetch", (event) => {
  if (event.request.mode === "navigate" && event.request.url.startsWith(self.registration.scope)) {
    event.respondWith(Response.redirect(destination, 302));
  }
});
