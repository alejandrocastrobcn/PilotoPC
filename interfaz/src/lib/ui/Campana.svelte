<script lang="ts">
  import { Bell } from '@lucide/svelte';
  import { tienda } from '../tienda.svelte';
  let { tam = 38 }: { tam?: number } = $props();
  const n = $derived(tienda.sinLeer);
</script>

<button class="campana" style="--tam: {tam}px" onclick={() => tienda.verAvisos()}
  aria-label={n ? `Avisos (${n} sin leer)` : 'Avisos'} title="Avisos">
  <Bell size={Math.round(tam * 0.5)} strokeWidth={2} />
  {#if n}<span class="globo numeros">{n > 9 ? '9+' : n}</span>{/if}
</button>

<style>
  .campana {
    position: relative; flex: none; display: grid; place-items: center; width: var(--tam); height: var(--tam); border: 0;
    border-radius: 12px; background: transparent; color: var(--texto-2); transition: background var(--rapido), color var(--rapido);
  }
  .campana:hover { background: var(--superficie-2); color: var(--texto); }
  .globo {
    position: absolute; top: 3px; right: 2px; min-width: 17px; height: 17px; padding: 0 4px; border-radius: 99px;
    background: #ef4444; color: #fff; font-size: 10.5px; font-weight: 700; line-height: 17px; text-align: center;
    box-shadow: 0 0 0 2px var(--fondo-2); animation: aparecer var(--rapido) both;
  }
</style>
