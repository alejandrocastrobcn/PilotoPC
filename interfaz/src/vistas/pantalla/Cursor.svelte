<script lang="ts">
  // El puntero del ratón del PC (la imagen no lo trae: se pinta aquí, con su forma y en su sitio).
  let { x, y, forma = 'flecha', visible = true, tam = 1 }: {
    x: number; y: number; forma?: string; visible?: boolean; tam?: number;
  } = $props();

  // punto exacto del clic dentro del dibujo (en píxeles del dibujo de 24×24)
  const PUNTA: Record<string, [number, number]> = {
    flecha: [3, 2], progreso: [3, 2], mano: [9, 2], texto: [12, 12], espera: [12, 12], cruz: [12, 12],
    mover: [12, 12], prohibido: [12, 12], redim_nwse: [12, 12], redim_nesw: [12, 12], redim_we: [12, 12], redim_ns: [12, 12],
  };
  const f = $derived(PUNTA[forma] ? forma : 'flecha');
  const giro = $derived(f === 'redim_nwse' ? 45 : f === 'redim_nesw' ? -45 : f === 'redim_ns' ? 90 : 0);
  const p = $derived(PUNTA[f]);
</script>

<div class="cursor" class:oculto={!visible} style:transform="translate({x - p[0] * tam}px, {y - p[1] * tam}px) scale({tam})" aria-hidden="true">
  <svg width="24" height="24" viewBox="0 0 24 24">
    {#if f === 'flecha' || f === 'progreso'}
      <path d="M3 2 L3 18.5 L7.2 14.6 L10 21 L12.9 19.8 L10.2 13.5 L16 13.3 Z" fill="#fff" stroke="#000" stroke-width="1.3" stroke-linejoin="round" />
      {#if f === 'progreso'}
        <circle cx="18" cy="18" r="4" fill="none" stroke="#000" stroke-width="3" />
        <circle class="gira" cx="18" cy="18" r="4" fill="none" stroke="#22d3ee" stroke-width="2" stroke-dasharray="14 12" />
      {/if}
    {:else if f === 'texto'}
      <path d="M8.5 4h7M8.5 20h7M12 4v16" stroke="#000" stroke-width="3.6" stroke-linecap="round" />
      <path d="M8.5 4h7M8.5 20h7M12 4v16" stroke="#fff" stroke-width="1.6" stroke-linecap="round" />
    {:else if f === 'mano'}
      <path d="M9 2.6c1 0 1.8.8 1.8 1.8v6.2l.3-.1V9c0-1 .8-1.7 1.7-1.7s1.7.8 1.7 1.7v1.4c.2-.8.9-1.3 1.7-1.3.9 0 1.7.8 1.7 1.7v1.3c.2-.6.8-1 1.5-1 .9 0 1.6.7 1.6 1.6v3.6c0 3.3-2.5 6.2-6 6.2h-1.6c-2 0-3.6-.9-4.7-2.5l-3.4-5c-.5-.8-.3-1.8.4-2.3.7-.5 1.7-.4 2.3.3l1.3 1.6V4.4c0-1 .8-1.8 1.7-1.8z" fill="#fff" stroke="#000" stroke-width="1.2" stroke-linejoin="round" />
    {:else if f === 'espera'}
      <circle cx="12" cy="12" r="7.5" fill="none" stroke="#000" stroke-width="4.4" />
      <circle class="gira" cx="12" cy="12" r="7.5" fill="none" stroke="#22d3ee" stroke-width="2.6" stroke-dasharray="26 21" stroke-linecap="round" />
    {:else if f === 'cruz'}
      <path d="M12 3v18M3 12h18" stroke="#000" stroke-width="3.4" stroke-linecap="round" />
      <path d="M12 3v18M3 12h18" stroke="#fff" stroke-width="1.4" stroke-linecap="round" />
    {:else if f === 'prohibido'}
      <circle cx="12" cy="12" r="8" fill="#fff" stroke="#000" stroke-width="1.3" />
      <circle cx="12" cy="12" r="5.6" fill="none" stroke="#ef4444" stroke-width="2.4" />
      <path d="M8 16 16 8" stroke="#ef4444" stroke-width="2.4" />
    {:else if f === 'mover'}
      <path d="M12 2.5l3 3.2h-2v5.3h5.3v-2l3.2 3-3.2 3v-2H13v5.3h2l-3 3.2-3-3.2h2V13H5.7v2l-3.2-3 3.2-3v2H11V5.7H9z" fill="#fff" stroke="#000" stroke-width="1.1" stroke-linejoin="round" />
    {:else}
      <g transform="rotate({giro} 12 12)">
        <path d="M2.5 12l4.2-4v2.6h10.6V8l4.2 4-4.2 4v-2.6H6.7V16z" fill="#fff" stroke="#000" stroke-width="1.1" stroke-linejoin="round" />
      </g>
    {/if}
  </svg>
</div>

<style>
  .cursor {
    position: absolute; left: 0; top: 0; z-index: 4; width: 24px; height: 24px; pointer-events: none;
    transform-origin: 0 0; filter: drop-shadow(0 1px 2px rgba(0, 0, 0, 0.5)); will-change: transform;
  }
  .cursor.oculto { visibility: hidden; }
  svg { display: block; overflow: visible; }
  .gira { transform-origin: center; transform-box: fill-box; animation: girar 0.9s linear infinite; }
</style>
