<script lang="ts">
  import type { Snippet } from 'svelte';
  let {
    valor = $bindable(''), etiqueta, ayuda, error, tipo = 'text', sufijo, marcador, min, max, paso,
    deshabilitado = false, alConfirmar, alEscribir, autocompletar = 'off', ancho = true, extra, ...resto
  }: {
    valor?: string | number; etiqueta?: string; ayuda?: string; error?: string | null; tipo?: string; sufijo?: string;
    marcador?: string; min?: number | string; max?: number | string; paso?: number | string; deshabilitado?: boolean;
    alConfirmar?: (v: string) => void; alEscribir?: (v: string) => void; autocompletar?: AutoFill;
    ancho?: boolean; extra?: Snippet; [k: string]: unknown;
  } = $props();
  const id = 'c' + Math.random().toString(36).slice(2, 9);
</script>

<div class="campo" class:ancho class:con-error={!!error}>
  {#if etiqueta}<label for={id}>{etiqueta}</label>{/if}
  <div class="caja" class:deshabilitado>
    <input {id} type={tipo} bind:value={valor} placeholder={marcador} {min} {max} step={paso} disabled={deshabilitado}
      autocomplete={autocompletar} spellcheck="false"
      oninput={(e) => alEscribir?.((e.currentTarget as HTMLInputElement).value)}
      onchange={(e) => alConfirmar?.((e.currentTarget as HTMLInputElement).value)}
      onkeydown={(e) => { if (e.key === 'Enter') (e.currentTarget as HTMLInputElement).blur(); }}
      {...resto} />
    {#if sufijo}<span class="sufijo">{sufijo}</span>{/if}
    {@render extra?.()}
  </div>
  {#if error}<p class="error">{error}</p>{:else if ayuda}<p class="ayuda">{ayuda}</p>{/if}
</div>

<style>
  .campo { display: flex; flex-direction: column; gap: 7px; min-width: 0; }
  .ancho { width: 100%; }
  label { font-weight: 520; font-size: 14px; }
  .caja {
    display: flex; align-items: center; gap: 8px; height: 42px; padding: 0 12px 0 14px; background: var(--fondo-2);
    border: 1px solid var(--borde-2); border-radius: var(--radio-s); transition: border-color var(--rapido), box-shadow var(--rapido);
  }
  .caja:focus-within { border-color: rgba(34, 211, 238, 0.55); box-shadow: var(--anillo); }
  .con-error .caja { border-color: rgba(248, 113, 113, 0.6); }
  .deshabilitado { opacity: 0.55; }
  input { flex: 1; min-width: 0; height: 100%; border: 0; background: none; font-size: 14.5px; }
  input::placeholder { color: var(--texto-3); }
  input[type='number'] { font-variant-numeric: tabular-nums; }
  input[type='number']::-webkit-inner-spin-button { opacity: 0.4; }
  .sufijo { color: var(--texto-3); font-size: 13px; flex-shrink: 0; }
  .ayuda { color: var(--texto-3); font-size: 12.5px; line-height: 1.4; }
  .error { color: var(--error); font-size: 12.5px; }
</style>
