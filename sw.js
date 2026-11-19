/* KB TOPRAK — service worker (çevrimdışı çalışma)
   Güncelleme: uygulama dosyaları değiştiğinde CACHE sürümünü artırın (ör. kbtoprak-v3).
   - Sayfa açılışları (navigate): önce ağ (4 sn sınır), olmazsa önbellekteki index.html.
   - Aynı kökenli diğer GET istekleri: önbellekten hemen ver, arkada yenile (stale-while-revalidate).
   - GET olmayan ve başka kökenli istekler hiç ele alınmaz (tarayıcıya bırakılır). */
"use strict";
const CACHE = "kbtoprak-v3";
const SHELL = [
  "./",
  "./index.html",
  "./gizlilik.html",
  "./manifest.webmanifest",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/icon-maskable-512.png",
  "./icons/apple-touch-icon.png",
  "./icons/favicon.svg"
];
const NAV_TIMEOUT_MS = 4000;
const INDEX_URL = new URL("./index.html", self.location).href;

self.addEventListener("install", event => {
  event.waitUntil(
    caches.open(CACHE).then(cache => cache.addAll(SHELL.map(u => new Request(u, { cache: "reload" }))))
  );
  // skipWaiting yalnızca sayfa "SKIP_WAITING" isteyince (kullanıcı "Yenile"ye bastığında)
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k.startsWith("kbtoprak-") && k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("message", event => {
  if (event.data === "SKIP_WAITING") self.skipWaiting();
});

// Takvim bildirimine dokunulunca: açık uygulama sekmesi varsa öne getirilip Takvim'e gidilir, yoksa Takvim açılır
self.addEventListener("notificationclick", event => {
  event.notification.close();
  const target = new URL("./index.html#/takvim", self.location).href;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(list => {
      for (const c of list) {
        if (new URL(c.url).origin === self.location.origin && "focus" in c) {
          // Sayfayı yeniden yüklemeden Takvim'e geçilir: açık form ve girilen değerler kaybolmaz
          try { c.postMessage({ type: "open-route", route: "takvim" }); } catch (e) {}
          return c.focus().catch(() => {});
        }
      }
      return self.clients.openWindow ? self.clients.openWindow(target) : undefined;
    })
  );
});

function putInCache(request, response) {
  if (response && response.ok && response.type === "basic") {
    const copy = response.clone();
    caches.open(CACHE).then(cache => cache.put(request, copy)).catch(() => {});
  }
  return response;
}

function networkWithTimeout(request, ms) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("timeout")), ms);
    fetch(request).then(
      res => { clearTimeout(timer); resolve(res); },
      err => { clearTimeout(timer); reject(err); }
    );
  });
}

// Cloudflare Pages /index.html → / ve /gizlilik.html → /gizlilik yönlendirmesi yapar; yönlendirme
// sonucu saklanan yanıtlar sayfa açılışında doğrudan kullanılamaz, bu yüzden "temiz" bir kopyası verilir.
function cleanResponse(res) {
  if (!res || !res.redirected) return res;
  return res.blob().then(body => new Response(body, { status: res.status, statusText: res.statusText, headers: res.headers }));
}

function isShellPath(pathname) {
  return pathname.endsWith("/") || pathname.endsWith("/index.html");
}

async function handleNavigate(event) {
  const req = event.request;
  const url = new URL(req.url);
  const shell = isShellPath(url.pathname);
  try {
    const res = await networkWithTimeout(req, NAV_TIMEOUT_MS);
    // Uygulama kabuğu her zaman index.html anahtarıyla saklanır; diğer sayfalar (gizlilik.html) kendi adresiyle
    if (res && res.ok) putInCache(shell ? INDEX_URL : url.origin + url.pathname, res);
    return res; // ağdan gelen her yanıt (404 ve yönlendirme dahil) olduğu gibi verilir
  } catch (err) {
    const cache = await caches.open(CACHE);
    const keys = shell ? [INDEX_URL, url.origin + url.pathname] : [url.origin + url.pathname, INDEX_URL];
    for (const k of keys) {
      const hit = await cache.match(k, { ignoreSearch: true });
      if (hit) return cleanResponse(hit);
    }
    return new Response("<!doctype html><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>KB TOPRAK</title><p style=\"font-family:system-ui,sans-serif;padding:24px\">İnternet bağlantısı yok ve uygulama henüz bu cihaza kaydedilmedi. Bağlantı gelince yeniden deneyin.</p>",
      { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } });
  }
}

async function staleWhileRevalidate(event) {
  const cache = await caches.open(CACHE);
  const cached = await cache.match(event.request, { ignoreSearch: true });
  const network = fetch(event.request).then(res => putInCache(event.request, res)).catch(() => null);
  if (cached) {
    event.waitUntil(network);
    return cached;
  }
  const res = await network;
  return res || new Response("", { status: 504, statusText: "offline" });
}

self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET") return;
  let url;
  try { url = new URL(req.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;
  if (req.mode === "navigate") { event.respondWith(handleNavigate(event)); return; }
  // Service worker dosyasının kendisi ve tarayıcı önbelleğini atlayan istekler ele alınmaz
  if (url.pathname.endsWith("/sw.js") || req.cache === "no-store") return;
  event.respondWith(staleWhileRevalidate(event));
});
