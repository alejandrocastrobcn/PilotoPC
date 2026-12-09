import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { fileURLToPath } from 'node:url';

// El lanzador de la app Android (huella, vincular, elegir PC…). Va dentro de la APK (assets/app) y la app lo
// sirve en http://127.0.0.1:PUERTO/_app/ desde su pasarela local, el mismo origen que la interfaz del PC.
export default defineConfig({
  root: fileURLToPath(new URL('./src/app', import.meta.url)),
  base: './',
  publicDir: false,
  plugins: [svelte()],
  build: {
    outDir: fileURLToPath(new URL('../movil/android/app/src/main/assets/app', import.meta.url)),
    emptyOutDir: true,
    target: 'es2020',
    assetsInlineLimit: 0,
    modulePreload: { polyfill: false },
  },
});
