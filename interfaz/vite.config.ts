import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';

// La interfaz se compila dentro de piloto/web (la sirve PilotoPC). Rutas relativas («./»), para que funcione
// igual en el PC (http://127.0.0.1), en la WiFi, por el túnel (https) y dentro de la app Android.
export default defineConfig({
  base: './',
  plugins: [svelte()],
  build: {
    outDir: '../piloto/web',
    emptyOutDir: true,
    target: 'es2020',
    assetsInlineLimit: 0,
    chunkSizeWarningLimit: 900,
  },
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8765',
      '/ws': { target: 'ws://127.0.0.1:8765', ws: true },
    },
  },
});
