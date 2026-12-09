<script lang="ts">
  import { CircleCheck, TriangleExclamationPoint, CircleExclamationPoint, Info, X } from '@lucide/svelte';
  import { tienda } from '../tienda.svelte';
  const ICONOS = { ok: CircleCheck, aviso: TriangleExclamationPoint, error: CircleExclamationPoint, info: Info };

  // Van en la «capa superior» del navegador (popover) para verse también encima de una hoja abierta,
  // que si no los tapa con su fondo oscuro.
  let caja: HTMLDivElement | undefined = $state();
  const ultimo = $derived(tienda.avisos.at(-1)?.id);
  $effect(() => {
    const id = ultimo;
    if (!caja || typeof caja.showPopover !== 'function') return;
    const abierta = caja.matches(':popover-open');
    if (id === undefined) {
      if (abierta) caja.hidePopover();
      return;
    }
    // si hay una hoja abierta (quizá abierta después), se vuelven a subir encima
    if (abierta && !document.querySelector('dialog[open]')) return;
    if (abierta) caja.hidePopover();
    caja.showPopover();
  });
</script>

<div class="avisos" popover="manual" bind:this={caja} aria-live="polite">
  {#each tienda.avisos as a (a.id)}
    {@const Icono = ICONOS[a.tipo] ?? Info}
    <div class="nota {a.tipo}" role={a.tipo === 'error' ? 'alert' : 'status'}>
      <Icono size={19} strokeWidth={2.2} />
      <div class="texto">
        <strong>{a.titulo}</strong>
        {#if a.texto}<span>{a.texto}</span>{/if}
      </div>
      <button class="cerrar" aria-label="Cerrar aviso" onclick={() => tienda.quitarAviso(a.id)}><X size={15} /></button>
    </div>
  {/each}
</div>

<style>
  .avisos {
    position: fixed; z-index: 100; inset: auto 20px 20px auto; margin: 0; padding: 0; border: 0; background: none;
    color: inherit; overflow: visible; display: flex; flex-direction: column; gap: 10px;
    width: min(380px, calc(100vw - 24px)); pointer-events: none;
  }
  .avisos[popover]:not(:popover-open) { display: none; }
  .nota {
    pointer-events: auto; display: flex; align-items: flex-start; gap: 12px; padding: 14px 14px 14px 16px;
    background: rgba(24, 28, 38, 0.92); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
    border: 1px solid var(--borde-2); border-radius: 16px; box-shadow: 0 18px 40px -12px rgba(0, 0, 0, 0.7);
    animation: entrar 260ms cubic-bezier(0.2, 0.7, 0.2, 1);
  }
  .nota > :global(svg) { flex-shrink: 0; margin-top: 1px; }
  .ok > :global(svg) { color: var(--ok); }
  .aviso > :global(svg) { color: var(--aviso); }
  .error > :global(svg) { color: var(--error); }
  .info > :global(svg) { color: var(--acento); }
  .texto { display: flex; flex-direction: column; gap: 2px; flex: 1; min-width: 0; font-size: 14px; }
  .texto span { color: var(--texto-2); font-size: 13px; overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 4;
    line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
  .cerrar { border: 0; background: none; color: var(--texto-3); padding: 2px; border-radius: 6px; display: flex; }
  .cerrar:hover { color: var(--texto); background: var(--superficie-3); }
  @keyframes entrar { from { opacity: 0; transform: translateY(10px) scale(0.98); } }
  @media (max-width: 760px) {
    .avisos { inset: calc(12px + var(--seguro-arriba)) 12px auto 12px; width: auto; }
  }
</style>
