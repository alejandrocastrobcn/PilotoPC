// PilotoPC 2.0: sin caché (la interfaz siempre viene del PC, así nunca se queda una versión vieja).
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(
  caches.keys().then((k) => Promise.all(k.map((n) => caches.delete(n)))).then(() => self.clients.claim())));
self.addEventListener('fetch', () => {});

// Avisos del PC (se muestran desde la página abierta): al tocarlos, volver a PilotoPC y abrir la campana.
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((lista) => {
    for (const c of lista) {
      if ('focus' in c) {
        c.postMessage({ t: 'ver-avisos' });
        return c.focus();
      }
    }
    return self.clients.openWindow('./#/inicio');
  }));
});
