<script lang="ts">
  let { estado = 'apagado', latido = false }: { estado?: 'ok' | 'aviso' | 'error' | 'activo' | 'apagado'; latido?: boolean } = $props();
</script>

<span class="punto {estado}" class:latido aria-hidden="true"></span>

<style>
  .punto { display: inline-block; width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; background: var(--texto-3); }
  .ok { background: var(--ok); box-shadow: 0 0 10px rgba(52, 211, 153, 0.7); }
  .aviso { background: var(--aviso); box-shadow: 0 0 10px rgba(251, 191, 36, 0.6); }
  .error { background: var(--error); box-shadow: 0 0 10px rgba(248, 113, 113, 0.7); }
  .activo { background: var(--acento); box-shadow: 0 0 12px rgba(34, 211, 238, 0.85); }
  .latido { animation: latido 1.4s ease-in-out infinite; }
</style>
