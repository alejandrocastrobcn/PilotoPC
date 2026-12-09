import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { fileURLToPath } from 'node:url';

// El lanzador: página fija (GitHub Pages) para entrar en tu PC desde el navegador de otro ordenador.
// Se compila aparte en la carpeta «lanzador/» de la raíz del proyecto.
export default defineConfig({
  root: fileURLToPath(new URL('./src/lanzador', import.meta.url)),
  base: './',
  publicDir: false,
  plugins: [svelte()],
  build: {
    outDir: fileURLToPath(new URL('../lanzador', import.meta.url)),
    emptyOutDir: true,
    target: 'es2020',
    assetsInlineLimit: 0,
  },
});
