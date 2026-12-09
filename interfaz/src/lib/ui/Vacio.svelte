<script lang="ts">
  import type { Component, Snippet } from 'svelte';
  let { icono, titulo, texto, children }: { icono?: Component; titulo: string; texto?: string; children?: Snippet } = $props();
  const Icono = $derived(icono);
</script>

<div class="vacio">
  {#if Icono}<div class="icono"><Icono size={26} strokeWidth={1.8} /></div>{/if}
  <h3>{titulo}</h3>
  {#if texto}<p class="secundario">{texto}</p>{/if}
  {@render children?.()}
</div>

<style>
  .vacio { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 8px; padding: 44px 20px; }
  .icono {
    display: grid; place-items: center; width: 58px; height: 58px; margin-bottom: 6px; border-radius: 18px;
    background: var(--superficie-2); border: 1px solid var(--borde); color: var(--acento);
  }
  p { max-width: 380px; font-size: 14px; margin-bottom: 8px; }
</style>
