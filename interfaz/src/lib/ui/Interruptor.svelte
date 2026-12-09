<script lang="ts">
  let { activo = $bindable(false), etiqueta, ayuda, deshabilitado = false, alCambiar, nombre }: {
    activo?: boolean; etiqueta?: string; nombre?: string; ayuda?: string; deshabilitado?: boolean; alCambiar?: (v: boolean) => void;
  } = $props();
  const id = 'i' + Math.random().toString(36).slice(2, 9);
  function cambiar() {
    if (deshabilitado) return;
    activo = !activo;
    alCambiar?.(activo);
  }
</script>

<div class="interruptor" class:deshabilitado>
  {#if etiqueta}
    <label for={id} class="texto">
      <span class="etiqueta">{etiqueta}</span>
      {#if ayuda}<span class="ayuda">{ayuda}</span>{/if}
    </label>
  {/if}
  <button {id} type="button" role="switch" aria-checked={activo} aria-label={etiqueta || nombre} class="pista" class:activo
    disabled={deshabilitado} onclick={cambiar}>
    <span class="bola"></span>
  </button>
</div>

<style>
  .interruptor { display: flex; align-items: center; justify-content: space-between; gap: 16px; min-height: 44px; }
  .texto { display: flex; flex-direction: column; gap: 2px; cursor: pointer; }
  .etiqueta { font-weight: 520; }
  .ayuda { color: var(--texto-3); font-size: 13px; line-height: 1.4; }
  .pista {
    position: relative; flex-shrink: 0; width: 46px; height: 28px; border-radius: 99px; border: 0; padding: 0;
    background: var(--superficie-3); transition: background var(--suave), box-shadow var(--suave);
  }
  .pista.activo { background: var(--degradado); box-shadow: 0 0 18px -4px rgba(34, 211, 238, 0.7); }
  .bola {
    position: absolute; top: 3px; left: 3px; width: 22px; height: 22px; border-radius: 50%; background: #f4f6fa;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.4); transition: transform var(--suave);
  }
  .activo .bola { transform: translateX(18px); }
  .deshabilitado { opacity: 0.5; }
  .deshabilitado .texto { cursor: default; }
</style>
