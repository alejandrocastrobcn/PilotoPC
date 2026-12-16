<script lang="ts">
  import { Smartphone, Settings, Stethoscope, Info, ChevronRight, LogOut, Brain, Bell, ClipboardList, ScrollText, Monitor, AppWindow, Swords, ScreenShare, TabletSmartphone } from '@lucide/svelte';
  import { onMount } from 'svelte';
  import { espejoMovil } from '../lib/espejoMovil.svelte';
  import CompartirPantalla from './movil/CompartirPantalla.svelte';
  import { llamarNativo } from '../lib/android';
  import { tienda } from '../lib/tienda.svelte';
  import { conexion } from '../lib/api';
  import Logo from '../lib/Logo.svelte';
  import Punto from '../lib/ui/Punto.svelte';
  import Hoja from '../lib/ui/Hoja.svelte';
  import Boton from '../lib/ui/Boton.svelte';

  const entradas = [
    { href: '#/dispositivos', titulo: 'Dispositivos', texto: 'Vincular, PIN y permisos', icono: Smartphone },
    { href: '#/ajustes/ia', titulo: 'Inteligencia artificial', texto: 'Modelo y velocidad', icono: Brain },
    { href: '#/ajustes', titulo: 'Ajustes', texto: 'Todo lo demás', icono: Settings },
    ...(conexion.android ? [{ href: '#/ajustes/app', titulo: 'Esta app', texto: 'Huella, avisos y versión', icono: AppWindow }] : []),
    { href: '#/ajustes/diagnostico', titulo: 'Diagnóstico', texto: 'Revisar y arreglar', icono: Stethoscope },
    { href: '#/ajustes/acerca', titulo: 'Acerca de', texto: 'Versión y actualizaciones', icono: Info },
  ];
  let confirmar = $state(false);
  let hojaEspejo = $state(false);
  onMount(() => espejoMovil.enganchar());
  const rapidas = $derived([
    ...(espejoMovil.posible ? [
      { titulo: 'Compartir pantalla con el PC', texto: espejoMovil.activo ? 'Compartiendo ahora' : 'Que el PC vea y maneje este móvil',
        icono: ScreenShare, accion: () => (hojaEspejo = true), globo: 0 },
    ] : []),
    ...(tienda.quien?.tipo !== 'movil' ? [
      { titulo: 'Manejar el móvil', texto: 'Ver y usar tu móvil desde aquí', icono: TabletSmartphone, accion: () => (location.hash = '#/movil'), globo: 0 },
    ] : []),
    { titulo: 'Avisos', texto: tienda.sinLeer ? `${tienda.sinLeer} sin leer` : 'Lo que ha pasado en el PC', icono: Bell,
      accion: () => tienda.verAvisos(), globo: tienda.sinLeer },
    { titulo: 'Minecraft', texto: tienda.jugador?.activo ? 'El bot está jugando' : 'El bot juega solo a Bedwars', icono: Swords,
      accion: () => (location.hash = '#/minecraft'), globo: 0 },
    ...(!tienda.esLocal ? [
      { titulo: 'Portapapeles', texto: 'Copiar y pegar entre el móvil y el PC', icono: ClipboardList, accion: () => (tienda.hojaPortapapeles = true), globo: 0 },
      { titulo: 'Resultados', texto: 'Lo que han guardado las tareas', icono: ScrollText, accion: () => (location.hash = '#/resultados'), globo: 0 },
    ] : []),
  ]);
</script>

<div class="mas">
  <div class="pc">
    <Logo tam={44} />
    <div>
      <strong>{tienda.pc?.nombre ?? 'Tu PC'}</strong>
      <span class="secundario pequeno fila-estado">
        <Punto estado={tienda.conectado ? 'ok' : 'aviso'} latido={!tienda.conectado} />
        {tienda.conectado ? 'Conectado' : 'Reconectando…'} · PilotoPC {tienda.version}
      </span>
    </div>
  </div>

  <nav class="lista">
    {#each rapidas as e (e.titulo)}
      {@const Icono = e.icono}
      <button onclick={e.accion}>
        <span class="icono"><Icono size={18} /></span>
        <span class="texto"><span>{e.titulo}</span><span class="terciario diminuto">{e.texto}</span></span>
        {#if e.globo}<span class="globo numeros">{e.globo > 9 ? '9+' : e.globo}</span>{/if}
        <ChevronRight size={17} class="flecha" />
      </button>
    {/each}
  </nav>

  <nav class="lista">
    {#each entradas as e}
      {@const Icono = e.icono}
      <a href={e.href}>
        <span class="icono"><Icono size={18} /></span>
        <span class="texto"><span>{e.titulo}</span><span class="terciario diminuto">{e.texto}</span></span>
        <ChevronRight size={17} class="flecha" />
      </a>
    {/each}
  </nav>

  {#if conexion.android}
    <button class="salir cambiar" onclick={() => llamarNativo('cambiarPc')}><Monitor size={17} /> Cambiar de PC</button>
  {:else if !tienda.esLocal}
    <button class="salir" onclick={() => (confirmar = true)}><LogOut size={17} /> Desvincular este {tienda.quien?.tipo === 'movil' ? 'dispositivo' : 'navegador'}</button>
  {/if}
</div>

<Hoja bind:abierta={hojaEspejo} titulo="Manejar este móvil desde el PC" ancho={460}>
  <CompartirPantalla />
</Hoja>

<Hoja bind:abierta={confirmar} titulo="¿Desvincular este {tienda.quien?.tipo === 'movil' ? 'dispositivo' : 'navegador'}?" ancho={420}
  subtitulo="Para volver a entrar necesitarás un código nuevo del PC.">
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (confirmar = false)}>Cancelar</Boton>
    <Boton variante="peligro" onclick={async () => {
      confirmar = false;
      await tienda.salirDeEsteDispositivo();
    }}>Desvincular</Boton>
  {/snippet}
</Hoja>

<style>
  .mas { display: flex; flex-direction: column; gap: 18px; max-width: 560px; margin: 0 auto; }
  .pc {
    display: flex; align-items: center; gap: 14px; padding: 18px; border-radius: var(--radio-l);
    background: radial-gradient(120% 140% at 0% 0%, rgba(34, 211, 238, 0.1), transparent 60%), var(--superficie);
    border: 1px solid var(--borde);
  }
  .pc > div { display: flex; flex-direction: column; gap: 3px; }
  .pc strong { font-size: 17px; }
  .fila-estado { display: flex; align-items: center; gap: 7px; }
  .lista { display: flex; flex-direction: column; padding: 6px; border-radius: var(--radio-l); background: var(--superficie); border: 1px solid var(--borde); }
  .lista a, .lista button { display: flex; align-items: center; gap: 13px; padding: 11px 10px; border-radius: 12px; color: var(--texto); text-decoration: none;
    border: 0; background: none; text-align: left; font: inherit; }
  .lista a:active, .lista button:active { background: var(--superficie-2); }
  .globo { min-width: 20px; height: 20px; padding: 0 6px; border-radius: 99px; background: #ef4444; color: #fff; font-size: 11.5px; font-weight: 700; line-height: 20px; text-align: center; }
  .icono { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 11px; background: var(--superficie-2); color: var(--acento); }
  .texto { flex: 1; display: flex; flex-direction: column; font-weight: 520; }
  .lista :global(.flecha) { color: var(--texto-3); }
  .salir {
    display: flex; align-items: center; justify-content: center; gap: 8px; height: 48px; border-radius: 14px;
    border: 1px solid rgba(248, 113, 113, 0.22); background: var(--error-suave); color: var(--error); font-weight: 560;
  }
  .salir.cambiar { border-color: rgba(34, 211, 238, 0.28); background: var(--acento-suave); color: var(--acento); }
</style>
