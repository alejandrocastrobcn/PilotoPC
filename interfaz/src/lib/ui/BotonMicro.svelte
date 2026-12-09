<script lang="ts">
  import { onDestroy } from 'svelte';
  import { Mic } from '@lucide/svelte';
  import { Microfono, dictadoDisponible } from '../voz.svelte';
  import { tienda } from '../tienda.svelte';

  let { alTexto, parcial = $bindable(''), escuchando = $bindable(false), tam = 36, titulo = 'Dictar con la voz' }: {
    alTexto: (texto: string) => void; parcial?: string; escuchando?: boolean; tam?: number; titulo?: string;
  } = $props();

  const disponible = dictadoDisponible();
  const mic = new Microfono((t) => alTexto(t), (e) => tienda.avisar('aviso', 'Dictado', e, 6000));
  $effect(() => {
    parcial = mic.parcial;
    escuchando = mic.escuchando;
  });
  onDestroy(() => mic.parar());
</script>

{#if disponible}
  <button type="button" class="micro" class:escuchando={mic.escuchando} style="--tam: {tam}px" onclick={() => mic.alternar()}
    aria-pressed={mic.escuchando} aria-label={mic.escuchando ? 'Parar el dictado' : titulo} title={mic.escuchando ? 'Parar' : titulo}>
    {#if mic.escuchando}<span class="ondas" aria-hidden="true"></span>{/if}
    <Mic size={Math.round(tam * 0.47)} strokeWidth={2.1} />
  </button>
{/if}

<style>
  .micro {
    position: relative; flex: none; display: grid; place-items: center; width: var(--tam); height: var(--tam); border: 0;
    border-radius: 50%; background: var(--superficie-2); color: var(--texto-2);
    transition: background var(--rapido), color var(--rapido), transform var(--rapido);
  }
  .micro:hover { color: var(--texto); background: var(--superficie-3); }
  .micro:active { transform: scale(0.94); }
  .micro.escuchando { background: #ef4444; color: #fff; box-shadow: 0 0 0 4px rgba(239, 68, 68, 0.18), 0 6px 20px -4px rgba(239, 68, 68, 0.7); }
  .ondas {
    position: absolute; inset: -6px; border-radius: 50%; border: 2px solid rgba(239, 68, 68, 0.55);
    animation: onda 1.3s ease-out infinite; pointer-events: none;
  }
  @keyframes onda { from { transform: scale(0.85); opacity: 1; } to { transform: scale(1.45); opacity: 0; } }
</style>
