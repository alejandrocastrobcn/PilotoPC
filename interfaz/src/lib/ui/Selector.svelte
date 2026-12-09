<script lang="ts">
  import { ChevronDown } from '@lucide/svelte';
  let { valor = $bindable(''), opciones, etiqueta, ayuda, alCambiar, deshabilitado = false }: {
    valor?: string; opciones: { valor: string; etiqueta: string }[]; etiqueta?: string; ayuda?: string;
    alCambiar?: (v: string) => void; deshabilitado?: boolean;
  } = $props();
  const id = 's' + Math.random().toString(36).slice(2, 9);
</script>

<div class="selector">
  {#if etiqueta}<label for={id}>{etiqueta}</label>{/if}
  <div class="caja">
    <select {id} bind:value={valor} disabled={deshabilitado} onchange={() => alCambiar?.(valor)}>
      {#each opciones as o (o.valor)}<option value={o.valor}>{o.etiqueta}</option>{/each}
    </select>
    <ChevronDown size={16} />
  </div>
  {#if ayuda}<p class="ayuda">{ayuda}</p>{/if}
</div>

<style>
  .selector { display: flex; flex-direction: column; gap: 7px; }
  label { font-weight: 520; font-size: 14px; }
  .caja { position: relative; display: flex; align-items: center; }
  select {
    appearance: none; width: 100%; height: 42px; padding: 0 38px 0 14px; background: var(--fondo-2); color: var(--texto);
    border: 1px solid var(--borde-2); border-radius: var(--radio-s); font-size: 14.5px; cursor: pointer;
  }
  select:focus-visible { border-color: rgba(34, 211, 238, 0.55); box-shadow: var(--anillo); }
  select option { background: #151922; }
  .caja :global(svg) { position: absolute; right: 13px; pointer-events: none; color: var(--texto-3); }
  .ayuda { color: var(--texto-3); font-size: 12.5px; }
</style>
