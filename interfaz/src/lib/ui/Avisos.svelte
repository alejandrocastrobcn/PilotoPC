<script lang="ts">
  import { CircleCheck, TriangleExclamationPoint, CircleExclamationPoint, Info, X } from '@lucide/svelte';
  import { tienda } from '../tienda.svelte';
  const ICONOS = { ok: CircleCheck, aviso: TriangleExclamationPoint, error: CircleExclamationPoint, info: Info };
</script>

<div class="avisos" aria-live="polite">
  {#each tienda.avisos as a (a.id)}
    {@const Icono = ICONOS[a.tipo] ?? Info}
    <div class="aviso {a.tipo}" role={a.tipo === 'error' ? 'alert' : 'status'}>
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
    position: fixed; z-index: 100; right: 20px; bottom: 20px; display: flex; flex-direction: column; gap: 10px;
    width: min(380px, calc(100vw - 24px)); pointer-events: none;
  }
  .aviso {
    pointer-events: auto; display: flex; align-items: flex-start; gap: 12px; padding: 14px 14px 14px 16px;
    background: rgba(24, 28, 38, 0.92); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
    border: 1px solid var(--borde-2); border-radius: 16px; box-shadow: 0 18px 40px -12px rgba(0, 0, 0, 0.7);
    animation: entrar 260ms cubic-bezier(0.2, 0.7, 0.2, 1);
  }
  .aviso > :global(svg) { flex-shrink: 0; margin-top: 1px; }
  .ok > :global(svg) { color: var(--ok); }
  .aviso.aviso > :global(svg) { color: var(--aviso); }
  .error > :global(svg) { color: var(--error); }
  .info > :global(svg) { color: var(--acento); }
  .texto { display: flex; flex-direction: column; gap: 2px; flex: 1; min-width: 0; font-size: 14px; }
  .texto span { color: var(--texto-2); font-size: 13px; overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 4;
    line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
  .cerrar { border: 0; background: none; color: var(--texto-3); padding: 2px; border-radius: 6px; display: flex; }
  .cerrar:hover { color: var(--texto); background: var(--superficie-3); }
  @keyframes entrar { from { opacity: 0; transform: translateY(10px) scale(0.98); } }
  @media (max-width: 760px) {
    .avisos { right: 12px; left: 12px; width: auto; top: calc(12px + var(--seguro-arriba)); bottom: auto; }
  }
</style>
