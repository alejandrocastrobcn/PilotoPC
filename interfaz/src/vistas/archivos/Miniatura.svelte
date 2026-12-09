<script lang="ts">
  import { onMount } from 'svelte';
  import { imagenConLlave, miniatura } from '../../lib/archivos.svelte';

  let { ruta, tam = 40, radio = 10 }: { ruta: string; tam?: number; radio?: number } = $props();
  let url = $state('');
  let caja: HTMLSpanElement | undefined = $state();

  onMount(() => {
    if (!caja) return;
    let vivo = true;
    const io = new IntersectionObserver((e) => {
      if (!e[0]?.isIntersecting) return;
      io.disconnect();
      imagenConLlave(miniatura(ruta, tam > 100 ? 384 : 128)).then((u) => { if (vivo) url = u; }).catch(() => {});
    }, { rootMargin: '200px' });
    io.observe(caja);
    return () => {
      vivo = false;
      io.disconnect();
    };
  });
</script>

<span class="mini" bind:this={caja} style="--tam: {tam}px; --radio: {radio}px" class:cargada={!!url}>
  {#if url}<img src={url} alt="" draggable="false" />{/if}
</span>

<style>
  .mini {
    flex: none; display: block; width: var(--tam); height: var(--tam); border-radius: var(--radio); overflow: hidden;
    background: linear-gradient(110deg, var(--superficie-2) 30%, var(--superficie-3) 50%, var(--superficie-2) 70%);
    background-size: 300% 100%; animation: brillar 1.4s linear infinite;
  }
  .mini.cargada { animation: none; background: var(--superficie-2); }
  img { width: 100%; height: 100%; object-fit: cover; display: block; animation: aparecer var(--rapido) both; }
  @keyframes brillar { from { background-position: 100% 0; } to { background-position: -100% 0; } }
</style>
