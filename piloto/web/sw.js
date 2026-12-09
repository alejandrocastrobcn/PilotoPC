// Service worker mínimo: permite "instalar" el panel como app (en HTTPS, p. ej. con Tailscale).
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});
