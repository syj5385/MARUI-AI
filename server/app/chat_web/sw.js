"use strict";

const CACHE_VERSION = "marui-pwa-v15";
const PRECACHE_URLS = [
  "/offline.html",
  "/conversions/themes.css?v=muted-palettes-1",
  "/keys/style.css?v=v1.0.0-logo",
  "/conversions/style.css?v=v1.0.0-logo",
  "/conversions/style.css?v=muted-palettes-1",
  "/conversions/theme.js?v=muted-palettes-1",
  "/manifest.webmanifest",
  "/favicon.ico?v=ye-ivory-1",
  "/apple-touch-icon.png?v=ye-ivory-1",
  "/conversions/cat-icon.svg?v=ye-ivory-1",
  "/conversions/marui-logo.png?v=ye-logo-1",
  "/conversions/cat-touch-icon.png?v=ye-ivory-1",
  "/conversions/icon-192.png?v=ye-ivory-1",
  "/conversions/icon-512.png?v=ye-ivory-1",
  "/conversions/icon-maskable-512.png?v=ye-ivory-1",
  "/conversions/markdown-it.js",
];

const CACHE_FIRST_PATTERNS = [
  /^\/offline\.html$/,
  /^\/manifest\.webmanifest$/,
  /^\/favicon\.ico$/,
  /^\/apple-touch-icon\.png$/,
  /^\/conversions\/markdown-it\.js$/,
  /^\/conversions\/(?:cat-icon\.svg|marui-logo\.png|cat-touch-icon\.png|icon-192\.png|icon-512\.png|icon-maskable-512\.png)$/,
];

const STATIC_NETWORK_FIRST_PATTERNS = [
  /^\/conversions\/(?:themes\.css|themes\.json|style\.css|app\.js|schedules\.js|theme\.js|skills\.js|updates\.js|pwa\.js|runner\.js|calendar\.js)$/,
  /^\/keys\/(?:style\.css|app\.js|actions\.js)$/,
  /^\/guides\/(?:style\.css|app\.js)$/,
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_VERSION)
      .then((cache) => cache.addAll(PRECACHE_URLS))
      .catch(() => undefined),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE_VERSION).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

function isSensitiveOrApi(pathname) {
  return (
    pathname.startsWith("/v1/")
    || pathname === "/health"
    || pathname === "/sw.js"
    || pathname === "/conversions/update.md"
  );
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (isSensitiveOrApi(url.pathname)) return;

  // HTML navigations: always Network First, never store private HTML in SW cache; fall back to offline.html.
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request).catch(async () => {
        const cached = await caches.match("/offline.html");
        return cached || new Response("오프라인 상태입니다.", {
          status: 503,
          headers: { "Content-Type": "text/plain; charset=utf-8" },
        });
      }),
    );
    return;
  }

  // Immutable / icon / vendor assets: Cache First
  if (CACHE_FIRST_PATTERNS.some((pattern) => pattern.test(url.pathname))) {
    event.respondWith(
      caches.match(request).then((cached) => {
        if (cached) return cached;
        return fetch(request).then((response) => {
          if (response && response.ok && response.type === "basic") {
            const copy = response.clone();
            caches.open(CACHE_VERSION).then((cache) => cache.put(request, copy)).catch(() => undefined);
          }
          return response;
        });
      }),
    );
    return;
  }

  // App JS/CSS: Network First so deployments immediately serve fresh code, with cache fallback when offline.
  if (STATIC_NETWORK_FIRST_PATTERNS.some((pattern) => pattern.test(url.pathname))) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok && response.type === "basic") {
            const copy = response.clone();
            caches.open(CACHE_VERSION).then((cache) => cache.put(request, copy)).catch(() => undefined);
          }
          return response;
        })
        .catch(() => caches.match(request)),
    );
  }
});

self.addEventListener("push", event => {
  const data = event.data?.json() || {};
  const url = /^\/conversions\?(?:session=sess_|result=turn_)[a-f0-9]{32}$/.test(data.url) ? data.url : "/conversions";
  event.waitUntil(self.registration.showNotification("Marui", {
    body: data.body || "새 메시지가 도착했습니다.", silent: !!data.silent,
    icon: "/conversions/icon-192.png?v=ye-ivory-1", data: {url}
  }));
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || "/conversions";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if ("focus" in client) {
          if (client.url.includes(target)) return client.focus();
        }
      }
      if (self.clients.openWindow) return self.clients.openWindow(target);
      return undefined;
    }),
  );
});
