<script lang="ts">
  import type { Snippet } from 'svelte';
  import { X } from '@lucide/svelte';
  import Boton from './Boton.svelte';

  let { abierta = $bindable(false), titulo, subtitulo, ancho = 560, alCerrar, children, pie }: {
    abierta?: boolean; titulo?: string; subtitulo?: string; ancho?: number; alCerrar?: () => void;
    children?: Snippet; pie?: Snippet;
  } = $props();

  let dialogo: HTMLDialogElement | undefined = $state();

  $effect(() => {
    if (!dialogo) return;
    if (abierta && !dialogo.open) dialogo.showModal();
    else if (!abierta && dialogo.open) dialogo.close();
  });

  function cerrar() {
    abierta = false;
    alCerrar?.();
  }
</script>

<dialog bind:this={dialogo} style="--ancho: {ancho}px" onclose={() => { if (abierta) cerrar(); }}
  onclick={(e) => { if (e.target === dialogo) cerrar(); }}>
  {#if abierta}
    <div class="contenido">
      <header>
        <div>
          {#if titulo}<h2>{titulo}</h2>{/if}
          {#if subtitulo}<p class="secundario pequeno">{subtitulo}</p>{/if}
        </div>
        <Boton variante="fantasma" tam="s" icono={X} titulo="Cerrar" onclick={cerrar} />
      </header>
      <div class="cuerpo">{@render children?.()}</div>
      {#if pie}<footer>{@render pie()}</footer>{/if}
    </div>
  {/if}
</dialog>

<style>
  dialog {
    width: min(var(--ancho), calc(100vw - 32px)); max-height: min(86vh, 900px); padding: 0; border: 1px solid var(--borde-2);
    border-radius: 22px; background: #12151d; color: var(--texto); box-shadow: 0 30px 80px -20px rgba(0, 0, 0, 0.8);
    overflow: hidden;
  }
  dialog[open] { animation: entrar 220ms cubic-bezier(0.2, 0.7, 0.2, 1); }
  dialog::backdrop { background: rgba(4, 6, 10, 0.6); backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px); }
  .contenido { display: flex; flex-direction: column; max-height: inherit; }
  header { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; padding: 22px 22px 0; }
  header p { margin-top: 4px; }
  .cuerpo { padding: 18px 22px 22px; overflow: auto; }
  footer { display: flex; justify-content: flex-end; gap: 10px; padding: 14px 22px; border-top: 1px solid var(--borde); background: var(--fondo-2); }
  @keyframes entrar { from { opacity: 0; transform: translateY(12px) scale(0.985); } }
  @media (max-width: 760px) {
    dialog { width: 100vw; max-width: 100vw; margin: auto 0 0; border-radius: 22px 22px 0 0; max-height: 92vh;
      border-bottom: 0; padding-bottom: var(--seguro-abajo); }
    dialog[open] { animation: subir 260ms cubic-bezier(0.2, 0.7, 0.2, 1); }
    @keyframes subir { from { transform: translateY(40%); opacity: 0.4; } }
  }
</style>
