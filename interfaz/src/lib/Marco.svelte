<script lang="ts">
  import type { Snippet } from 'svelte';
  import { House, MonitorSmartphone, ListTodo, ScrollText, Smartphone, Settings, Ellipsis, Square, Eye, FolderOpen, Clapperboard, Circle, Swords, TabletSmartphone } from '@lucide/svelte';
  import { tienda } from './tienda.svelte';
  import { rutas } from './rutas.svelte';
  import Logo from './Logo.svelte';
  import Punto from './ui/Punto.svelte';
  import Campana from './ui/Campana.svelte';
  import { post } from './api';

  let { children }: { children: Snippet } = $props();

  const remoto = $derived(!tienda.esLocal);
  const enMovil = $derived(tienda.quien?.tipo === 'movil');
  const entradas = $derived([
    { id: 'inicio', etiqueta: 'Inicio', icono: House },
    ...(remoto ? [{ id: 'pantalla', etiqueta: 'Pantalla', icono: MonitorSmartphone }] : []),
    ...(enMovil ? [] : [{ id: 'movil', etiqueta: 'Móvil', icono: TabletSmartphone }]),
    { id: 'tareas', etiqueta: 'Tareas', icono: ListTodo },
    { id: 'archivos', etiqueta: 'Archivos', icono: FolderOpen },
    { id: 'minecraft', etiqueta: 'Minecraft', icono: Swords },
    { id: 'resultados', etiqueta: 'Resultados', icono: ScrollText },
    { id: 'dispositivos', etiqueta: 'Dispositivos', icono: Smartphone },
    { id: 'ajustes', etiqueta: 'Ajustes', icono: Settings },
  ]);
  // móvil: cinco a mano; lo demás, en «Más»
  const inferior = $derived([
    { id: 'inicio', etiqueta: 'Inicio', icono: House },
    ...(remoto ? [{ id: 'pantalla', etiqueta: 'Pantalla', icono: MonitorSmartphone }] : []),
    { id: 'tareas', etiqueta: 'Tareas', icono: ListTodo },
    { id: 'archivos', etiqueta: 'Archivos', icono: FolderOpen },
    ...(remoto ? [] : [{ id: 'resultados', etiqueta: 'Resultados', icono: ScrollText }]),
    { id: 'mas', etiqueta: 'Más', icono: Ellipsis },
  ]);
  const enMas = $derived(['mas', 'dispositivos', 'ajustes', 'diagnostico', 'minecraft', 'movil', ...(remoto ? ['resultados'] : [])].includes(rutas.seccion));
  const macro = $derived(tienda.macroSonando);
  const grabandoPC = $derived(tienda.grabacion?.donde === 'pc' && (tienda.grabacion.estado === 'cuenta' || tienda.grabacion.estado === 'grabando') ? tienda.grabacion : null);

  const m = $derived(tienda.estado.modelo);
  const estadoModelo = $derived(m.descargando ? 'aviso' : m.ok === true ? 'ok' : m.ok === false ? 'error' : 'apagado');
  const p = $derived(tienda.estado.progreso);
  const viendo = $derived(tienda.esLocal ? tienda.viendo : []);
  let cortando = $state(false);
  async function cortar() {
    cortando = true;
    await tienda.hacer('POST', '/api/pantalla/cortar', {}, 'Conexión cortada');
    cortando = false;
  }
  const fase = $derived(p?.fase === 'pensando' ? 'Pensando' : p?.fase === 'actuando' ? 'Actuando' : p?.fase === 'mirando' ? 'Mirando' : 'Preparando');
</script>

<div class="marco" class:pantalla-completa={rutas.seccion === 'pantalla' || (rutas.seccion === 'movil' && !!rutas.sub)}>
  <aside class="lateral solo-escritorio">
    <div class="cabeza-lateral">
      <a class="marca" href="#/inicio" aria-label="PilotoPC, inicio">
        <Logo tam={30} />
        <span>PilotoPC</span>
      </a>
      <Campana tam={36} />
    </div>
    <nav aria-label="Secciones">
      {#each entradas as e (e.id)}
        {@const Icono = e.icono}
        <a href="#/{e.id}" class:activa={rutas.seccion === e.id} aria-current={rutas.seccion === e.id ? 'page' : undefined}>
          <Icono size={18} strokeWidth={2} />
          <span>{e.etiqueta}</span>
          {#if e.id === 'inicio' && tienda.ocupado}<Punto estado="activo" latido />{/if}
        </a>
      {/each}
    </nav>
    <div class="pie-lateral">
      <a class="estado-ia" href="#/ajustes/ia" title={m.texto}>
        <Punto estado={estadoModelo} latido={m.descargando || m.ok === null} />
        <div>
          <span class="nombre">{m.nombre || 'Modelo de IA'}</span>
          <span class="detalle">{m.descargando ? 'Descargando…' : m.ok ? 'Lista' : m.ok === false ? 'No disponible' : 'Comprobando…'}</span>
        </div>
      </a>
      <div class="version terciario">
        {#if remoto}
          <Punto estado={tienda.conectado ? 'ok' : 'aviso'} latido={!tienda.conectado} />
          {tienda.conectado ? `Conectado a ${tienda.pc?.nombre ?? 'tu PC'}` : 'Reconectando…'}
        {:else}
          PilotoPC {tienda.version}
        {/if}
      </div>
    </div>
  </aside>

  <main>
    {#if !tienda.conectado && tienda.fase === 'lista'}
      <div class="sin-conexion" role="status"><Punto estado="aviso" latido /> Reconectando con el PC…</div>
    {/if}
    {#if viendo.length}
      <div class="viendo" role="status">
        <span class="ojo"><Eye size={15} /></span>
        <span class="quien">
          {#if viendo.length === 1}<strong>«{viendo[0]}»</strong> está viendo tu pantalla
          {:else}<strong>{viendo.length} dispositivos</strong> están viendo tu pantalla ({viendo.join(', ')}){/if}
        </span>
        <button onclick={cortar} disabled={cortando}>Cortar</button>
      </div>
    {/if}
    {@render children()}
  </main>

  {#if macro || grabandoPC}
    <div class="trabajando macro" role="status">
      <a href="#/tareas/macros" class="info">
        {#if grabandoPC}<span class="rec"><Circle size={12} fill="currentColor" /></span>
        {:else}<span class="icono-macro"><Clapperboard size={15} /></span>{/if}
        <span class="texto">
          {#if grabandoPC}
            <strong>{grabandoPC.estado === 'cuenta' ? `Grabando en ${grabandoPC.n}…` : 'Grabando una macro en el PC'}</strong>
            <span>Pulsa {(grabandoPC.tecla ?? 'f12').toUpperCase()} en el PC para terminar</span>
          {:else if macro}
            <strong>Macro «{macro.nombre}»</strong>
            <span>Paso {macro.paso} de {macro.total}{macro.reps !== 1 ? ` · vuelta ${macro.rep}${macro.reps ? ` de ${macro.reps}` : ''}` : ''}</span>
          {/if}
        </span>
      </a>
      <button class="parar" onclick={() => post(grabandoPC ? '/api/macros/grabar/parar' : '/api/macros/detener')} aria-label={grabandoPC ? 'Terminar la grabación' : 'Detener la macro'}>
        <Square size={13} fill="currentColor" /> <span>{grabandoPC ? 'Terminar' : 'Detener'}</span>
      </button>
    </div>
  {:else if tienda.ocupado && rutas.seccion !== 'inicio' && rutas.seccion !== 'pantalla' && !(rutas.seccion === 'movil' && rutas.sub)}
    <div class="trabajando" role="status">
      <a href="#/inicio" class="info">
        <span class="anillo"></span>
        <span class="texto">
          <strong>{tienda.estado.trabajo?.instruccion || 'Trabajando…'}</strong>
          <span>{p?.paso ? `Paso ${p.paso}${p.max ? ` de ${p.max}` : ''} · ${fase}` : 'Preparando…'}</span>
        </span>
      </a>
      <button class="parar" onclick={() => post('/api/detener')} aria-label="Detener la tarea">
        <Square size={13} fill="currentColor" /> <span>Detener</span>
      </button>
    </div>
  {/if}

  <nav class="inferior solo-movil" class:oculta={rutas.seccion === 'pantalla' || (rutas.seccion === 'movil' && !!rutas.sub)} aria-label="Secciones">
    {#each inferior as e (e.id)}
      {@const Icono = e.icono}
      {@const activa = e.id === 'mas' ? enMas : rutas.seccion === e.id}
      <a href="#/{e.id}" class:activa aria-current={activa ? 'page' : undefined}>
        <span class="icono"><Icono size={21} strokeWidth={activa ? 2.3 : 1.9} />{#if e.id === 'mas' && tienda.sinLeer}<span class="globo-mas"></span>{/if}</span>
        <span>{e.etiqueta}</span>
      </a>
    {/each}
  </nav>
</div>

<style>
  .marco { display: grid; grid-template-columns: var(--barra-lateral) 1fr; height: 100%; }
  .lateral {
    display: flex; flex-direction: column; gap: 6px; padding: 18px 14px; background: var(--fondo-2);
    border-right: 1px solid var(--borde); min-height: 0;
  }
  .cabeza-lateral { display: flex; align-items: center; justify-content: space-between; gap: 6px; padding-bottom: 16px; }
  .marca { display: flex; align-items: center; gap: 11px; padding: 6px 10px; color: var(--texto); font-weight: 680;
    font-size: 17px; letter-spacing: -0.02em; text-decoration: none; }
  .marca:hover { text-decoration: none; }
  nav { display: flex; flex-direction: column; gap: 2px; }
  nav a {
    position: relative; display: flex; align-items: center; gap: 12px; height: 40px; padding: 0 12px; border-radius: 11px;
    color: var(--texto-2); font-weight: 520; font-size: 14.5px; text-decoration: none;
    transition: background var(--rapido), color var(--rapido);
  }
  nav a :global(.punto) { margin-left: auto; }
  nav a:hover { background: var(--superficie); color: var(--texto); }
  nav a.activa { background: var(--superficie-2); color: var(--texto); }
  nav a.activa::before {
    content: ''; position: absolute; left: -14px; top: 10px; bottom: 10px; width: 3px; border-radius: 0 3px 3px 0;
    background: var(--degradado); box-shadow: 0 0 12px rgba(34, 211, 238, 0.8);
  }
  nav a.activa :global(svg) { color: var(--acento); }
  .pie-lateral { margin-top: auto; display: flex; flex-direction: column; gap: 10px; }
  .estado-ia {
    display: flex; align-items: center; gap: 11px; padding: 11px 12px; border-radius: 13px; background: var(--superficie);
    border: 1px solid var(--borde); text-decoration: none; color: var(--texto);
  }
  .estado-ia:hover { border-color: var(--borde-2); }
  .estado-ia div { display: flex; flex-direction: column; min-width: 0; }
  .estado-ia .nombre { font-size: 13px; font-weight: 560; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .estado-ia .detalle { font-size: 12px; color: var(--texto-3); }
  .version { display: flex; align-items: center; gap: 8px; padding: 0 12px 2px; font-size: 12px; }

  main { position: relative; overflow-y: auto; overflow-x: hidden; min-width: 0; scroll-behavior: smooth; }
  .sin-conexion {
    position: sticky; top: 0; z-index: 20; display: flex; align-items: center; justify-content: center; gap: 9px;
    padding: 8px; background: rgba(251, 191, 36, 0.1); color: var(--aviso); font-size: 13px; font-weight: 520;
    backdrop-filter: blur(10px); border-bottom: 1px solid rgba(251, 191, 36, 0.18);
  }

  .viendo {
    position: sticky; top: 0; z-index: 21; display: flex; align-items: center; justify-content: center; gap: 10px;
    padding: 8px 14px; background: linear-gradient(90deg, rgba(34, 211, 238, 0.13), rgba(139, 92, 246, 0.13));
    border-bottom: 1px solid rgba(34, 211, 238, 0.22); font-size: 13.5px; color: var(--texto);
    backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
  }
  .viendo .ojo { display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%; background: rgba(34, 211, 238, 0.18); color: var(--acento); animation: latido 2s ease-in-out infinite; }
  .viendo .quien { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .viendo strong { font-weight: 620; }
  .viendo button {
    flex-shrink: 0; height: 28px; padding: 0 14px; border: 0; border-radius: 99px; background: #ef4444; color: #fff;
    font: 600 12.5px var(--letra);
  }
  .viendo button:hover { background: #f05252; }
  .viendo button:disabled { opacity: 0.6; }

  .trabajando {
    position: fixed; z-index: 40; left: calc(var(--barra-lateral) / 2 + 50%); translate: -50% 0; /* «translate» y no «transform»: la animación de entrada usa transform */
    bottom: 22px; display: flex; align-items: center; gap: 6px; padding: 6px 6px 6px 8px; max-width: min(620px, calc(100vw - var(--barra-lateral) - 40px));
    background: rgba(22, 26, 35, 0.9); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
    border: 1px solid var(--borde-2); border-radius: 99px; box-shadow: 0 20px 50px -14px rgba(0, 0, 0, 0.8), var(--brillo);
    animation: aparecer var(--suave) both;
  }
  .trabajando .info { display: flex; align-items: center; gap: 12px; min-width: 0; padding: 4px 8px; color: var(--texto); text-decoration: none; }
  .anillo {
    flex-shrink: 0; width: 22px; height: 22px; border-radius: 50%;
    background: conic-gradient(from var(--angulo), var(--acento), var(--acento-2), transparent 70%);
    -webkit-mask: radial-gradient(circle, transparent 6.5px, #000 7px); mask: radial-gradient(circle, transparent 6.5px, #000 7px);
    animation: brillo-borde 1.1s linear infinite;
  }
  .trabajando .texto { display: flex; flex-direction: column; min-width: 0; line-height: 1.3; }
  .trabajando strong { font-size: 13.5px; font-weight: 580; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .trabajando .texto span { font-size: 12px; color: var(--texto-2); }
  .parar {
    display: flex; align-items: center; gap: 7px; flex-shrink: 0; height: 36px; padding: 0 16px; border: 0; border-radius: 99px;
    background: #ef4444; color: white; font-weight: 600; font-size: 13.5px;
  }
  .parar:hover { background: #f05252; }
  .macro { border-color: rgba(139, 92, 246, 0.35); }
  .icono-macro { flex: none; display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%; background: rgba(139, 92, 246, 0.18); color: #a78bfa; }
  .rec { flex: none; display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%; background: rgba(239, 68, 68, 0.18); color: #ef4444; animation: latido 1.2s ease-in-out infinite; }
  .globo-mas { position: absolute; top: 3px; right: 12px; width: 8px; height: 8px; border-radius: 50%; background: #ef4444; box-shadow: 0 0 0 2px rgba(13, 15, 21, 0.9); }

  /* móvil en horizontal viendo la pantalla del PC: todo el ancho para la imagen */
  @media (max-height: 520px) and (orientation: landscape) and (pointer: coarse) {
    .marco.pantalla-completa { grid-template-columns: 1fr; }
    .marco.pantalla-completa .lateral { display: none !important; }
  }

  @media (max-width: 760px) {
    .marco { grid-template-columns: 1fr; grid-template-rows: 1fr auto; }
    main { padding-bottom: calc(var(--barra-inferior) + var(--seguro-abajo) + 8px); }
    .marco.pantalla-completa main { padding-bottom: 0; }
    .inferior.oculta { display: none !important; }
    .inferior {
      position: fixed; z-index: 50; left: 0; right: 0; bottom: 0; display: flex; justify-content: space-around;
      height: calc(var(--barra-inferior) + var(--seguro-abajo)); padding: 6px 6px var(--seguro-abajo);
      background: rgba(13, 15, 21, 0.86); backdrop-filter: blur(22px) saturate(1.4); -webkit-backdrop-filter: blur(22px) saturate(1.4);
      border-top: 1px solid var(--borde); flex-direction: row; gap: 0;
    }
    .inferior a {
      flex: 1; flex-direction: column; justify-content: center; gap: 3px; height: auto; padding: 0; border-radius: 12px;
      font-size: 11px; font-weight: 540; color: var(--texto-3);
    }
    .inferior a:hover { background: none; }
    .inferior a.activa { background: none; color: var(--texto); }
    .inferior a.activa::before { display: none; }
    .inferior .icono { position: relative; display: grid; place-items: center; width: 52px; height: 28px; border-radius: 99px; transition: background var(--rapido); }
    .inferior a.activa .icono { background: var(--acento-suave); }
    .trabajando { left: 12px; right: 12px; translate: none; max-width: none; bottom: calc(var(--barra-inferior) + var(--seguro-abajo) + 10px); }
  }
</style>
