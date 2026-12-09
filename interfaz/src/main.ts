import '@fontsource-variable/inter';
import './estilos/global.css';
import { mount } from 'svelte';
import App from './App.svelte';

const app = mount(App, { target: document.getElementById('app')! });

if ('serviceWorker' in navigator && window.isSecureContext && !location.hostname.match(/^(127\.|localhost)/)) {
  navigator.serviceWorker.register('./sw.js').catch(() => {});
}

export default app;
