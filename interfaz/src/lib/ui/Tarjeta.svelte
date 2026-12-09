<script lang="ts">
  import type { Snippet } from 'svelte';
  let { titulo, subtitulo, acciones, children, relleno = true, destacada = false, clase = '' }: {
    titulo?: string; subtitulo?: string; acciones?: Snippet; children?: Snippet; relleno?: boolean;
    destacada?: boolean; clase?: string;
  } = $props();
</script>

<section class="tarjeta {clase}" class:relleno class:destacada>
  {#if titulo || acciones}
    <header>
      <div>
        {#if titulo}<h2>{titulo}</h2>{/if}
        {#if subtitulo}<p class="secundario pequeno">{subtitulo}</p>{/if}
      </div>
      {#if acciones}<div class="acciones">{@render acciones()}</div>{/if}
    </header>
  {/if}
  {@render children?.()}
</section>

<style>
  .tarjeta {
    position: relative; background: var(--superficie); border: 1px solid var(--borde); border-radius: var(--radio-l);
    box-shadow: var(--sombra); animation: aparecer var(--suave) both;
  }
  .relleno { padding: 22px; }
  .destacada::before {
    content: ''; position: absolute; inset: -1px; border-radius: inherit; padding: 1px; pointer-events: none;
    background: conic-gradient(from var(--angulo), transparent 0deg, rgba(34, 211, 238, 0.9) 60deg,
      rgba(139, 92, 246, 0.9) 120deg, transparent 180deg, transparent 360deg);
    -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
    mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
    -webkit-mask-composite: xor; mask-composite: exclude; animation: brillo-borde 3.2s linear infinite;
  }
  header { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 16px; }
  header h2 { font-size: 16.5px; }
  header p { margin-top: 3px; }
  .acciones { display: flex; gap: 6px; flex-shrink: 0; }
  @media (max-width: 760px) { .relleno { padding: 18px; } }
</style>
