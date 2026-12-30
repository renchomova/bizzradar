const CACHE = 'bizzradar-v16';
const ASSETS = [
  './',
  './index.html',
  './offline.html',
  './style.css',
  './app.js',
  './data.js',
  './seatmaps_links.js',
  './manifest.webmanifest',
  './logo.svg',
  './icon.svg',
  './icon-192.png',
  './icon-512.png',
  './icon-maskable-512.png',
  './apple-touch-icon.png',
  './og.png',
];

self.addEventListener('install', e => {
  e.waitUntil(
    caches.open(CACHE)
      .then(c => c.addAll(ASSETS.map(u => new Request(u, { cache: 'reload' }))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

// network-first: online vždy čerstvé dáta, offline z cache (navigácia → offline.html)
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  e.respondWith(
    fetch(e.request, { cache: 'no-store' })
      .then(resp => {
        const copy = resp.clone();
        caches.open(CACHE).then(c => c.put(e.request, copy)).catch(() => {});
        return resp;
      })
      .catch(() => caches.match(e.request).then(hit => {
        if (hit) return hit;
        if (e.request.mode === 'navigate') return caches.match('./offline.html');
        return Response.error();
      }))
  );
});
