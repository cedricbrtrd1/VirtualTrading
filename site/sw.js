/* Service worker : l'app s'ouvre même hors connexion, les cours restent frais quand le réseau répond. */
const VERSION = 'pea-sim-20261128-2305';
const SHELL = ['./', './index.html', './manifest.webmanifest', './icons/icon-180.png', './icons/icon-192.png', './icons/icon-512.png', './data/history.json'];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(VERSION).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', event => {
  event.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k !== VERSION).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  const key = url.origin + url.pathname;

  // Données de cours : réseau d'abord, copie locale si hors connexion.
  if (url.pathname.endsWith('.json')) {
    event.respondWith(fetch(req).then(res => {
      if (res.ok) { const copy = res.clone(); caches.open(VERSION).then(c => c.put(key, copy)); }
      return res;
    }).catch(() => caches.match(key)));
    return;
  }

  // Application : copie locale immédiate, mise à jour en arrière-plan.
  event.respondWith(caches.match(key).then(hit => {
    const net = fetch(req).then(res => {
      if (res.ok) { const copy = res.clone(); caches.open(VERSION).then(c => c.put(key, copy)); }
      return res;
    }).catch(() => hit || caches.match(self.location.origin + self.location.pathname.replace(/sw\.js$/, '') + 'index.html'));
    return hit || net;
  }));
});
