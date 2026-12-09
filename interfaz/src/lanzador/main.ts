import '@fontsource-variable/inter';
import '../estilos/global.css';
import { mount } from 'svelte';
import Lanzador from './Lanzador.svelte';

export default mount(Lanzador, { target: document.getElementById('app')! });
