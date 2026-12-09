// PilotoPC 2.0: sin caché (la interfaz siempre viene del PC, así nunca se queda una versión vieja).
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(
  caches.keys().then((k) => Promise.all(k.map((n) => caches.delete(n)))).then(() => self.clients.claim())));
self.addEventListener('fetch', () => {});
