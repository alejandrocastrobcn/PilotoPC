<script lang="ts">
  // Actividad de seguridad del acceso remoto: vinculaciones, desvinculaciones, bloqueos, conexiones nuevas…
  import { Link, Unplug, ShieldBan, MapPin, Power, ShieldCheck, ChevronDown } from '@lucide/svelte';
  import type { Component } from 'svelte';
  import { tienda, type EventoSeguridad } from '../../lib/tienda.svelte';
  import { fecha, haceCuanto } from '../../lib/formato';
  import Tarjeta from '../../lib/ui/Tarjeta.svelte';

  const ICONOS: Record<string, { icono: Component; tono: string }> = {
    vinculado: { icono: Link, tono: 'ok' },
    desvinculado: { icono: Unplug, tono: 'neutro' },
    bloqueo: { icono: ShieldBan, tono: 'error' },
    conexion: { icono: MapPin, tono: 'info' },
    remoto: { icono: Power, tono: 'neutro' },
  };
  const VIA: Record<string, string> = { tunel: 'Internet', wifi: 'WiFi', local: 'Este PC' };

  let todos = $state(false);
  let error = $state(false);
  $effect(() => {
    if (tienda.seguridad === null) tienda.cargarSeguridad().catch(() => (error = true));
  });
  const eventos = $derived(tienda.seguridad ?? []);
  const visibles = $derived(todos ? eventos : eventos.slice(0, 6));
  const bloqueos = $derived(eventos.filter((e) => e.tipo === 'bloqueo' && tienda.ahora - e.ts < 900).length);
  const icono = (e: EventoSeguridad) => ICONOS[e.tipo] ?? { icono: ShieldCheck, tono: 'neutro' };
</script>

<Tarjeta titulo="Actividad" subtitulo="Quién se ha vinculado, desde dónde y los intentos bloqueados.">
  {#if bloqueos}
    <p class="alerta"><ShieldBan size={15} /> {bloqueos === 1 ? 'Hay una dirección bloqueada' : `Hay ${bloqueos} direcciones bloqueadas`} por intentos fallidos. No tienes que hacer nada: se desbloquean solas en 15 min.</p>
  {/if}
  {#if error}
    <p class="terciario pequeno">No pude cargar la actividad.</p>
  {:else if tienda.seguridad === null}
    <p class="terciario pequeno">Cargando…</p>
  {:else if !eventos.length}
    <p class="vacio terciario pequeno"><ShieldCheck size={16} /> Nada que contar todavía.</p>
  {:else}
    <ul>
      {#each visibles as e (e.ts + e.texto)}
        {@const i = icono(e)}
        <li>
          <span class="ico {i.tono}"><i.icono size={15} /></span>
          <div class="texto">
            <span>{e.texto}</span>
            <span class="terciario diminuto" title={fecha(e.ts)}>
              {haceCuanto(e.ts)}{#if e.via} · {VIA[e.via] ?? e.via}{/if}{#if e.ip && e.via !== 'local'} · <span class="mono">{e.ip}</span>{/if}
            </span>
          </div>
        </li>
      {/each}
    </ul>
    {#if eventos.length > 6}
      <button class="mas" onclick={() => (todos = !todos)}>
        {todos ? 'Ver menos' : `Ver todo (${eventos.length})`} <ChevronDown size={14} class={todos ? 'girado' : ''} />
      </button>
    {/if}
  {/if}
</Tarjeta>

<style>
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  li { display: flex; gap: 12px; align-items: flex-start; padding: 9px 2px; }
  li + li { border-top: 1px solid var(--borde); }
  .ico { flex: none; display: grid; place-items: center; width: 30px; height: 30px; border-radius: 10px; background: var(--superficie-2); color: var(--texto-3); }
  .ico.ok { background: var(--ok-suave); color: var(--ok); }
  .ico.error { background: var(--error-suave); color: var(--error); }
  .ico.info { background: var(--acento-suave); color: var(--acento); }
  .texto { display: flex; flex-direction: column; gap: 2px; min-width: 0; font-size: 14px; }
  .texto > span:first-child { overflow-wrap: anywhere; }
  .alerta {
    display: flex; gap: 8px; align-items: flex-start; margin: 0 0 12px; padding: 10px 12px; border-radius: 12px;
    background: var(--error-suave); color: var(--texto-2); font-size: 13px; line-height: 1.45;
  }
  .alerta :global(svg) { flex: none; color: var(--error); margin-top: 1px; }
  .vacio { display: flex; align-items: center; gap: 8px; }
  .mas {
    display: inline-flex; align-items: center; gap: 4px; margin-top: 6px; padding: 6px 8px; border: 0; border-radius: 8px;
    background: none; color: var(--texto-3); font-size: 13px;
  }
  .mas:hover { color: var(--texto); background: var(--superficie-2); }
  .mas :global(.girado) { transform: rotate(180deg); }
</style>
