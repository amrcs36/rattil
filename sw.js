/* رتّل — shell precache + the engine's model files kept after the first load.
   Two caches, versioned by name: bumping a version retires the old one on activate. */
const SHELL = 'rattil-shell-v2';
const MODELS = 'rattil-models-v1';
const SHELL_FILES = ['./', './index.html', './manifest.json',
                     './icon-192.png', './icon-512.png', './icon-maskable-512.png',
                     './assets/font-5fd4b46570.ttf', './assets/font-773ed749af.ttf', './assets/font-bd09d434c9.otf', './assets/font-d11c8c6fec.ttf', './assets/font-e2ee2edd0b.ttf', './assets/image-1003ddd455.png', './assets/image-2e22a3cb33.png', './assets/image-5ccc7250e8.png', './assets/image-80c6d70064.png'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    const keep = new Set([SHELL, MODELS]);
    for (const k of await caches.keys()) if (!keep.has(k)) await caches.delete(k);
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  /* the engine's models and runtime: keep them forever once fetched */
  if (url.hostname === 'tilawa.dev') {
    e.respondWith((async () => {
      const c = await caches.open(MODELS);
      const hit = await c.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res && (res.ok || res.type === 'opaque')) c.put(req, res.clone());
      return res;
    })());
    return;
  }

  /* a page load: the network decides, the cache answers when there is no network,
     so an update is never masked by a stale index.html */
  if (req.mode === 'navigate') {
    e.respondWith((async () => {
      try {
        const res = await fetch(req);
        const c = await caches.open(SHELL);
        c.put('./index.html', res.clone());
        return res;
      } catch (err) {
        const c = await caches.open(SHELL);
        return (await c.match('./index.html')) || (await c.match('./')) || Response.error();
      }
    })());
    return;
  }

  if (url.origin === self.location.origin) {
    e.respondWith((async () => {
      const c = await caches.open(SHELL);
      const hit = await c.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res && res.ok) c.put(req, res.clone());
      return res;
    })());
  }
});
