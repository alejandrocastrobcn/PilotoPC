<script lang="ts">
  import { onMount } from 'svelte';
  import { Download, RefreshCw, Play, ListTodo, Smartphone, Cpu, ChevronRight, Stethoscope, ClipboardList } from '@lucide/svelte';
  import { tienda } from '../lib/tienda.svelte';
  import { MODOS } from '../lib/textos';
  import { saludo } from '../lib/formato';
  import { post } from '../lib/api';
  import Compositor from './inicio/Compositor.svelte';
  import Actividad from './inicio/Actividad.svelte';
  import ResultadoFinal from './inicio/ResultadoFinal.svelte';
  import Registro from './inicio/Registro.svelte';
  import Boton from '../lib/ui/Boton.svelte';
  import Punto from '../lib/ui/Punto.svelte';
  import Campana from '../lib/ui/Campana.svelte';
  import BotonesRapidos from './botones/BotonesRapidos.svelte';

  const m = $derived(tienda.estado.modelo);
  const prog = $derived(m.progreso);
  const nombrePc = $derived(tienda.pc?.nombre ?? 'tu PC');
  let lanzando = $state('');

  async function lanzar(nombre: string) {
    lanzando = nombre;
    await tienda.hacer('POST', '/api/tareas/ejecutar', { nombre });
    lanzando = '';
  }

  const icono = (modo: string) => MODOS.find((x) => x.valor === modo)?.icono ?? ListTodo;

  // los botones rápidos: a la derecha en pantallas anchas; debajo de «¿Qué hago por ti?» en el móvil
  const mq = matchMedia('(min-width: 1101px)');
  let ancha = $state(mq.matches);
  onMount(() => {
    const f = () => (ancha = mq.matches);
    mq.addEventListener('change', f);
    return () => mq.removeEventListener('change', f);
  });
</script>

{#snippet rapidos()}
  <section class="tarjeta">
    <div class="cabeza-tarjeta"><h3>Botones rápidos</h3></div>
    <BotonesRapidos compacto />
  </section>
{/snippet}

<div class="inicio">
  <header>
    <div>
      <p class="saludo secundario">{saludo()}{tienda.esLocal ? '' : ` · conectado a ${nombrePc}`}</p>
      <h1>¿Qué hago por ti?</h1>
    </div>
    <div class="herramientas">
      {#if !tienda.esLocal}
        <button class="herramienta" onclick={() => (tienda.hojaPortapapeles = true)} aria-label="Portapapeles" title="Portapapeles"><ClipboardList size={19} /></button>
      {/if}
      <span class="solo-movil"><Campana /></span>
    </div>
  </header>

  {#if m.descargando}
    <div class="aviso-ia descargando">
      <Download size={18} />
      <div class="texto">
        <strong>Descargando la IA{prog?.modelo ? ` · ${prog.modelo}` : ''}</strong>
        <span class="secundario pequeno">Solo la primera vez. Puedes seguir usando el PC mientras tanto.</span>
        <div class="barra"><span style="width: {prog?.pct ?? 0}%"></span></div>
      </div>
      <span class="pct numeros">{Math.round(prog?.pct ?? 0)} %</span>
    </div>
  {:else if m.ok === false}
    <div class="aviso-ia error">
      <Cpu size={18} />
      <div class="texto">
        <strong>La IA no está lista</strong>
        <span class="secundario pequeno">{m.texto}</span>
      </div>
      <div class="botones">
        <Boton tam="s" variante="fantasma" icono={RefreshCw} onclick={() => post('/api/modelo/comprobar')}>Reintentar</Boton>
        <Boton tam="s" variante="primario" icono={Download} onclick={() => tienda.hacer('POST', '/api/modelo/descargar', {})}>Descargar</Boton>
      </div>
    </div>
  {/if}

  {#if tienda.estado.bloqueo && !tienda.ocupado}
    <div class="aviso-ia">
      <Stethoscope size={18} />
      <div class="texto"><strong>{tienda.estado.bloqueo}</strong></div>
    </div>
  {/if}

  <div class="rejilla">
    <div class="principal">
      {#if tienda.ocupado}
        <Actividad />
      {:else}
        <Compositor />
        <ResultadoFinal />
      {/if}
      {#if !ancha}{@render rapidos()}{/if}
      <Registro alto={tienda.ocupado ? 'min(420px, 55vh)' : 'min(300px, 38vh)'} />
    </div>

    <aside class="lateral">
      {#if ancha}{@render rapidos()}{/if}
      <section class="tarjeta">
        <div class="cabeza-tarjeta">
          <h3>Tareas guardadas</h3>
          <a href="#/tareas" class="ver">Ver todas <ChevronRight size={14} /></a>
        </div>
        {#if tienda.tareas.length}
          <ul class="rapidas">
            {#each tienda.tareas.slice(0, 6) as t (t.nombre)}
              {@const Icono = icono(t.modo)}
              <li>
                <span class="mini-icono"><Icono size={15} /></span>
                <span class="nombre" title={t.instruccion}>{t.nombre}</span>
                <button class="lanzar" disabled={tienda.ocupado || !!lanzando} onclick={() => lanzar(t.nombre)}
                  aria-label="Ejecutar {t.nombre}" title="Ejecutar">
                  <Play size={13} fill="currentColor" />
                </button>
              </li>
            {/each}
          </ul>
        {:else}
          <p class="terciario pequeno vacio">Guarda lo que repites a menudo y lo tendrás aquí a un toque.</p>
        {/if}
      </section>

      <section class="tarjeta estado">
        <h3>Estado</h3>
        <a class="fila-estado" href="#/ajustes/ia">
          <Punto estado={m.descargando ? 'aviso' : m.ok ? 'ok' : m.ok === false ? 'error' : 'apagado'} latido={m.descargando || m.ok === null} />
          <span>IA</span>
          <span class="valor">{m.nombre || (m.ok ? 'Lista' : m.ok === false ? 'No disponible' : 'Comprobando…')}</span>
        </a>
        <a class="fila-estado" href="#/dispositivos">
          <Punto estado={tienda.sistema?.remoto ? 'ok' : 'apagado'} />
          <span>Acceso remoto</span>
          <span class="valor">{tienda.sistema?.remoto ? (tienda.sistema.tunel?.activo ? 'Cualquier red' : 'Solo tu WiFi') : 'Apagado'}</span>
        </a>
        <a class="fila-estado" href="#/dispositivos">
          <Smartphone size={14} />
          <span>Conectados</span>
          <span class="valor numeros">{Math.max(0, tienda.conexiones - (tienda.esLocal ? 1 : 0))} {tienda.esLocal ? 'dispositivos' : 'más'}</span>
        </a>
      </section>
    </aside>
  </div>
</div>

<style>
  .inicio { display: flex; flex-direction: column; gap: 22px; max-width: 1240px; margin: 0 auto; }
  header { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding-top: 6px; }
  .saludo { font-size: 14px; margin-bottom: 4px; }
  .herramientas { display: flex; align-items: center; gap: 4px; }
  .herramienta {
    display: grid; place-items: center; width: 38px; height: 38px; border: 0; border-radius: 12px; background: transparent; color: var(--texto-2);
  }
  .herramienta:hover { background: var(--superficie-2); color: var(--texto); }
  .rejilla { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 22px; align-items: start; }
  .principal { display: flex; flex-direction: column; gap: 18px; min-width: 0; }
  .lateral { display: flex; flex-direction: column; gap: 18px; position: sticky; top: 0; }
  @media (max-width: 1100px) {
    .rejilla { grid-template-columns: minmax(0, 1fr); }
    .lateral { position: static; display: grid; grid-template-columns: 1fr 1fr; }
  }
  @media (max-width: 760px) { .lateral { grid-template-columns: 1fr; } .inicio { gap: 18px; } }

  .tarjeta {
    display: flex; flex-direction: column; gap: 10px; padding: 16px; border-radius: var(--radio-l);
    background: var(--superficie); border: 1px solid var(--borde); box-shadow: var(--sombra);
  }
  .cabeza-tarjeta { display: flex; align-items: center; justify-content: space-between; }
  .ver { display: inline-flex; align-items: center; gap: 2px; font-size: 13px; color: var(--texto-3); }
  .ver:hover { color: var(--acento); text-decoration: none; }
  .rapidas { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
  .rapidas li { display: flex; align-items: center; gap: 10px; padding: 6px 6px 6px 4px; border-radius: 10px; }
  .rapidas li:hover { background: var(--superficie-2); }
  .mini-icono {
    flex: none; display: grid; place-items: center; width: 28px; height: 28px; border-radius: 8px;
    background: var(--superficie-3); color: var(--texto-2);
  }
  .nombre { flex: 1; min-width: 0; font-size: 14px; font-weight: 520; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .lanzar {
    flex: none; display: grid; place-items: center; width: 30px; height: 30px; border-radius: 50%; border: 0;
    background: var(--acento-suave); color: var(--acento); transition: transform var(--rapido), background var(--rapido);
  }
  .lanzar:hover:not(:disabled) { background: var(--acento); color: #06232a; transform: scale(1.06); }
  .lanzar:disabled { opacity: 0.35; cursor: default; }
  .vacio { padding: 4px 0 2px; line-height: 1.45; }

  .fila-estado {
    display: flex; align-items: center; gap: 10px; padding: 8px 6px; border-radius: 10px; color: var(--texto-2);
    font-size: 14px; text-decoration: none;
  }
  .fila-estado:hover { background: var(--superficie-2); text-decoration: none; }
  .fila-estado :global(svg) { color: var(--texto-3); }
  .valor { margin-left: auto; color: var(--texto); font-weight: 520; max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

  .aviso-ia {
    display: flex; align-items: center; gap: 14px; padding: 14px 18px; border-radius: var(--radio);
    background: var(--superficie); border: 1px solid var(--borde); animation: aparecer var(--suave) both;
  }
  .aviso-ia > :global(svg) { flex: none; color: var(--acento); }
  .aviso-ia.error { border-color: rgba(248, 113, 113, 0.25); background: linear-gradient(90deg, var(--error-suave), transparent 60%), var(--superficie); }
  .aviso-ia.error > :global(svg) { color: var(--error); }
  .aviso-ia .texto { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
  .aviso-ia .botones { display: flex; gap: 8px; flex-wrap: wrap; }
  .barra { height: 5px; margin-top: 6px; border-radius: 99px; background: var(--superficie-3); overflow: hidden; }
  .barra span { display: block; height: 100%; background: var(--degradado); border-radius: inherit; transition: width 500ms; }
  .pct { font-weight: 600; color: var(--acento); }
  @media (max-width: 760px) { .aviso-ia { flex-wrap: wrap; } }
</style>
