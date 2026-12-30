// Hält die Startseite auch ohne Verbindung bereit. Inhalte vom Server werden nie zwischengespeichert.
const V = "start-0.17.0", F = ["/", "/start.css", "/roboto.woff2", "/icon.svg", "/start.webmanifest", ...["start", "core", "look", "shell", "home", "files", "server", "house", "settings", "drawer", "dash", "login", "wm", "sites", "tube", "google", "plex", "past", "show", "leiste", "map", "orte", "mail", "cal"].map((x) => `/js/${x}.js`)];
self.addEventListener("install", (e) => e.waitUntil(caches.open(V).then((c) => c.addAll(F.map((u) => new Request(u, { cache: "reload" })))).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(caches.keys().then((k) => Promise.all(k.filter((x) => x !== V && x !== "show" && x !== "bild").map((x) => caches.delete(x)))).then(() => self.clients.claim())));
self.addEventListener("fetch", (e) => { const u = new URL(e.request.url); if (e.request.method !== "GET" || u.origin !== location.origin || u.search || !F.includes(u.pathname)) return;
  // Zuerst die gemerkte Fassung, dann ist die Seite sofort da. Meldet der Server eine neuere, holt core.js sie und lädt einmal neu
  e.respondWith((async () => { const c = await caches.open(V), hit = await c.match(u.pathname); if (hit) return hit; const r = await fetch(e.request); if (r.ok && r.type === "basic" && !r.redirected) c.put(u.pathname, r.clone()); return r; })()); });
