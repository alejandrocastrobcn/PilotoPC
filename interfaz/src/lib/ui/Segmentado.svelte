<script lang="ts" generics="T extends string">
  import type { Component } from 'svelte';
  let { opciones, valor = $bindable(), alCambiar, tam = 'm', ancho = false, etiqueta = 'Opciones' }: {
    opciones: { valor: T; etiqueta: string; icono?: Component }[]; valor: T; alCambiar?: (v: T) => void;
    tam?: 's' | 'm'; ancho?: boolean; etiqueta?: string;
  } = $props();
  let indice = $derived(Math.max(0, opciones.findIndex((o) => o.valor === valor)));
</script>

<div class="segmentado {tam}" class:ancho role="radiogroup" aria-label={etiqueta}
  style="--n: {opciones.length}; --i: {indice}">
  <span class="marca"></span>
  {#each opciones as o (o.valor)}
    {@const Icono = o.icono}
    <button type="button" role="radio" aria-checked={o.valor === valor} class:activo={o.valor === valor}
      onclick={() => { valor = o.valor; alCambiar?.(o.valor); }}>
      {#if Icono}<Icono size={tam === 's' ? 14 : 16} strokeWidth={2.1} />{/if}
      <span>{o.etiqueta}</span>
    </button>
  {/each}
</div>

<style>
  .segmentado {
    position: relative; display: inline-grid; grid-template-columns: repeat(var(--n), 1fr); padding: 3px;
    background: var(--fondo-2); border: 1px solid var(--borde); border-radius: 13px; isolation: isolate;
  }
  .ancho { display: grid; width: 100%; }
  .marca {
    position: absolute; z-index: -1; top: 3px; bottom: 3px; left: 3px;
    width: calc((100% - 6px) / var(--n)); transform: translateX(calc(var(--i) * 100%));
    background: var(--superficie-3); border-radius: 10px; border: 1px solid var(--borde-2);
    box-shadow: 0 2px 10px rgba(0, 0, 0, 0.35); transition: transform var(--suave);
  }
  button {
    display: inline-flex; align-items: center; justify-content: center; gap: 7px; border: 0; background: none;
    color: var(--texto-2); font-weight: 540; border-radius: 10px; transition: color var(--rapido); white-space: nowrap;
  }
  .m button { height: 36px; padding: 0 16px; font-size: 14px; }
  .s button { height: 28px; padding: 0 11px; font-size: 12.5px; }
  button:hover { color: var(--texto); }
  button.activo { color: var(--texto); }
  button.activo :global(svg) { color: var(--acento); }
  @media (max-width: 420px) { .m button { padding: 0 8px; gap: 5px; } }
</style>
