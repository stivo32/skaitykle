// This file has been created with the assistance of an AI tool.
const CACHE = "ltbook-5";
const FILES = ["./", "index.html", "style.css", "app.js", "card.js", "store.js", "words.js", "manifest.webmanifest", "icon.svg", "icon-192.png", "icon-512.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE)
    .then((cache) => cache.addAll(FILES.map((file) => new Request(file, { cache: "reload" }))))
    .then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k.startsWith("ltbook-") && k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

async function receive(request) {
  const file = (await request.formData()).get("book");
  if (file) await (await caches.open("shared")).put("shared", new Response(file));
  return Response.redirect("./?shared", 303);
}

self.addEventListener("fetch", (event) => {
  if (event.request.method === "POST" && new URL(event.request.url).pathname.endsWith("/share")) {
    event.respondWith(receive(event.request));
    return;
  }
  if (event.request.method !== "GET") return;
  event.respondWith(caches.match(event.request, { ignoreSearch: true }).then((found) => found ?? fetch(event.request)));
});
