import '@fontsource-variable/inter';
import '../estilos/global.css';
import { mount } from 'svelte';
import AppMovil from './AppMovil.svelte';

export default mount(AppMovil, { target: document.getElementById('app')! });
