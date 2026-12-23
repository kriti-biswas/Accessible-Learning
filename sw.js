'use strict';
/*
 * Service worker.
 * - App shell: precached on install, served cache-first. Bump SHELL_VERSION whenever a shell file changes.
 * - Chapter packs: written into "pack-<id>" caches by app.js; served from any cache first.
 * - Requests carrying ?fresh=… (used by app.js to download/update) skip the cache and go to the network.
 */
const SHELL_VERSION = 'v39';
const SHELL_CACHE = `shell-${SHELL_VERSION}`;
const SHELL_FILES = [
  './', 'index.html', 'app.js', 'styles.css', 'manifest.webmanifest',
  'icons/icon.svg', 'icons/icon-192.png', 'icons/icon-512.png', 'voice/mic-worklet.js',
];
const scoped = (path) => new URL(path, self.registration.scope).href;

self.addEventListener('install', (event) => {
  // cache: 'reload' skips the browser's HTTP cache, so a new version never precaches stale files
  event.waitUntil(caches.open(SHELL_CACHE)
    .then((c) => c.addAll(SHELL_FILES.map((f) => new Request(scoped(f), { cache: 'reload' }))))
    .then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k.startsWith('shell-') && k !== SHELL_CACHE).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Page loads (including QR links like ?pack=…) always get the cached shell.
  if (req.mode === 'navigate') {
    event.respondWith(caches.match(scoped('index.html')).then((r) => r || fetch(req)));
    return;
  }
  if (url.searchParams.has('fresh')) return; // explicit network fetch from app.js

  event.respondWith(caches.match(req).then((r) => r || fetch(req)));
});
