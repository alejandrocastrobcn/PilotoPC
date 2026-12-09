<script lang="ts">
  import { CircleCheck, CircleAlert, X, Upload, LoaderCircle, ChevronDown } from '@lucide/svelte';
  import { subidas } from '../../lib/archivos.svelte';
  import { bytes } from '../../lib/formato';

  let plegado = $state(false);
  const activas = $derived(subidas.activas.length);
  const total = $derived(subidas.lista.reduce((n, s) => n + s.tam, 0));
  const enviado = $derived(subidas.lista.reduce((n, s) => n + (s.estado === 'hecho' ? s.tam : s.enviado), 0));

  // si todo ha ido bien, el panel se va solo al rato (con errores se queda para que se vean)
  $effect(() => {
    const terminadas = subidas.lista.length > 0 && activas === 0;
    const conError = subidas.lista.some((s) => s.estado === 'error');
    if (!terminadas || conError) return;
    const t = setTimeout(() => subidas.limpiar(), 5000);
    return () => clearTimeout(t);
  });
</script>

{#if subidas.lista.length}
  <section class="panel" class:plegado aria-label="Subidas al PC">
    <header>
      <span class="icono">{#if activas}<LoaderCircle size={16} class="gira" />{:else}<Upload size={16} />{/if}</span>
      <div class="titulo">
        <strong>{activas ? `Subiendo ${activas} ${activas === 1 ? 'archivo' : 'archivos'}` : 'Subidas terminadas'}</strong>
        <span class="terciario diminuto numeros">{bytes(enviado)} de {bytes(total)}</span>
      </div>
      <button onclick={() => (plegado = !plegado)} aria-label={plegado ? 'Desplegar' : 'Plegar'} aria-expanded={!plegado}>
        <ChevronDown size={16} style="transform: rotate({plegado ? 180 : 0}deg)" />
      </button>
      {#if !activas}<button onclick={() => subidas.limpiar()} aria-label="Cerrar"><X size={16} /></button>{/if}
    </header>
    {#if !plegado}
      <ul>
        {#each subidas.lista as s (s.id)}
          {@const pct = s.tam ? Math.round(((s.estado === 'hecho' ? s.tam : s.enviado) / s.tam) * 100) : 100}
          <li class={s.estado}>
            <div class="fila">
              <span class="nombre" title={s.nombre}>{s.resultado?.nombre ?? s.nombre}</span>
              {#if s.estado === 'hecho'}<CircleCheck size={16} class="ok" />
              {:else if s.estado === 'error'}<CircleAlert size={16} class="mal" />
              {:else}<button class="quitar" onclick={() => subidas.quitar(s.id)} aria-label="Cancelar {s.nombre}"><X size={14} /></button>{/if}
            </div>
            {#if s.estado !== 'hecho'}
              <div class="barra"><span style="width: {pct}%"></span></div>
            {/if}
            <span class="detalle terciario diminuto numeros">
              {#if s.estado === 'error'}{s.error}
              {:else if s.estado === 'hecho'}{bytes(s.tam)}{s.destino ? ` · ${s.destino}` : ''}
              {:else if s.estado === 'reintentando'}Se cortó la conexión · reintentando…
              {:else if s.estado === 'esperando'}En cola · {bytes(s.tam)}
              {:else}{pct} % · {bytes(s.enviado)} de {bytes(s.tam)}{s.velocidad ? ` · ${bytes(s.velocidad)}/s` : ''}{/if}
            </span>
          </li>
        {/each}
      </ul>
    {/if}
  </section>
{/if}

<style>
  .panel {
    position: fixed; z-index: 45; right: 20px; bottom: 20px; width: min(360px, calc(100vw - 24px)); max-height: 50vh;
    display: flex; flex-direction: column; border-radius: 18px; background: rgba(22, 26, 35, 0.95);
    backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px); border: 1px solid var(--borde-2);
    box-shadow: 0 24px 60px -18px rgba(0, 0, 0, 0.85); animation: aparecer var(--suave) both; overflow: hidden;
  }
  header { display: flex; align-items: center; gap: 10px; padding: 12px 10px 12px 14px; }
  .icono { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 10px; background: var(--acento-suave); color: var(--acento); }
  .titulo { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .titulo strong { font-size: 13.5px; font-weight: 580; }
  header button { display: grid; place-items: center; width: 28px; height: 28px; border: 0; border-radius: 8px; background: none; color: var(--texto-3); }
  header button:hover { background: var(--superficie-3); color: var(--texto); }
  ul { list-style: none; margin: 0; padding: 0 14px 12px; display: flex; flex-direction: column; gap: 10px; overflow: auto; }
  li { display: flex; flex-direction: column; gap: 5px; }
  .fila { display: flex; align-items: center; gap: 8px; }
  .nombre { flex: 1; min-width: 0; font-size: 13px; font-weight: 520; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .fila :global(.ok) { color: var(--ok); }
  .fila :global(.mal) { color: var(--error); }
  .quitar { display: grid; place-items: center; width: 22px; height: 22px; border: 0; border-radius: 6px; background: none; color: var(--texto-3); }
  .quitar:hover { color: var(--texto); background: var(--superficie-3); }
  .barra { height: 4px; border-radius: 99px; background: var(--superficie-3); overflow: hidden; }
  .barra span { display: block; height: 100%; border-radius: inherit; background: var(--degradado); transition: width 300ms; }
  .reintentando .barra span { background: var(--aviso); }
  .error .detalle { color: var(--error); }
  @media (max-width: 760px) {
    .panel { right: 12px; left: 12px; width: auto; bottom: calc(var(--barra-inferior) + var(--seguro-abajo) + 10px); }
  }
</style>
