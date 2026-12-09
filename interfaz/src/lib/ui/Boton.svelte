<script lang="ts">
  import type { Component, Snippet } from 'svelte';
  import { LoaderCircle } from '@lucide/svelte';

  let {
    variante = 'secundario', tam = 'm', icono, cargando = false, deshabilitado = false, ancho = false,
    titulo, tipo = 'button', onclick, children, ...resto
  }: {
    variante?: 'primario' | 'secundario' | 'fantasma' | 'peligro' | 'peligro-suave';
    tam?: 's' | 'm' | 'l'; icono?: Component; cargando?: boolean; deshabilitado?: boolean; ancho?: boolean;
    titulo?: string; tipo?: 'button' | 'submit'; onclick?: (e: MouseEvent) => void; children?: Snippet;
    [k: string]: unknown;
  } = $props();
  const Icono = $derived(icono);
</script>

<button
  type={tipo}
  class="boton {variante} {tam}"
  class:ancho
  class:solo-icono={!children}
  disabled={deshabilitado || cargando}
  title={titulo}
  aria-label={!children ? titulo : undefined}
  aria-busy={cargando}
  {onclick}
  {...resto}
>
  {#if cargando}
    <LoaderCircle size={tam === 's' ? 15 : 17} class="gira" />
  {:else if Icono}
    <Icono size={tam === 's' ? 15 : tam === 'l' ? 19 : 17} strokeWidth={2.1} />
  {/if}
  {#if children}<span>{@render children()}</span>{/if}
</button>

<style>
  .boton {
    position: relative; display: inline-flex; align-items: center; justify-content: center; gap: 8px;
    border: 1px solid transparent; border-radius: var(--radio-s); font-weight: 560; letter-spacing: -0.005em;
    white-space: nowrap; user-select: none; transition: background var(--rapido), border-color var(--rapido),
      box-shadow var(--rapido), transform var(--rapido), opacity var(--rapido), color var(--rapido);
  }
  .boton:active:not(:disabled) { transform: scale(0.975); }
  .boton:disabled { opacity: 0.45; cursor: default; }
  .s { height: 32px; padding: 0 12px; font-size: 13px; border-radius: 10px; }
  .m { height: 40px; padding: 0 16px; font-size: 14px; }
  .l { height: 50px; padding: 0 24px; font-size: 15.5px; border-radius: 14px; }
  .solo-icono.s { width: 32px; padding: 0; }
  .solo-icono.m { width: 40px; padding: 0; }
  .solo-icono.l { width: 50px; padding: 0; }
  .ancho { width: 100%; }

  .primario { background: var(--degradado); color: #061018; box-shadow: 0 6px 22px -8px rgba(34, 211, 238, 0.6); }
  .primario:hover:not(:disabled) { box-shadow: var(--brillo); filter: brightness(1.06); }
  .secundario { background: var(--superficie-2); border-color: var(--borde-2); color: var(--texto); }
  .secundario:hover:not(:disabled) { background: var(--superficie-3); border-color: rgba(255, 255, 255, 0.16); }
  .fantasma { background: transparent; color: var(--texto-2); }
  .fantasma:hover:not(:disabled) { background: var(--superficie-2); color: var(--texto); }
  .peligro { background: #ef4444; color: white; box-shadow: 0 6px 22px -8px rgba(239, 68, 68, 0.7); }
  .peligro:hover:not(:disabled) { background: #f05252; }
  .peligro-suave { background: var(--error-suave); color: var(--error); border-color: rgba(248, 113, 113, 0.18); }
  .peligro-suave:hover:not(:disabled) { background: rgba(248, 113, 113, 0.2); }
  :global(.gira) { animation: girar 0.9s linear infinite; }
</style>
