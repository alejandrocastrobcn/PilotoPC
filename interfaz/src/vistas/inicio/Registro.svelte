<script lang="ts">
  import { tick } from 'svelte';
  import { Copy, ArrowDown, Trash } from '@lucide/svelte';
  import { tienda, type Linea } from '../../lib/tienda.svelte';
  import Segmentado from '../../lib/ui/Segmentado.svelte';

  let { alto = 'auto' }: { alto?: string } = $props();

  type Filtro = 'todo' | 'importante' | 'pensamiento';
  let filtro = $state<Filtro>('todo');
  let caja: HTMLDivElement | undefined = $state();
  let pegado = $state(true);
  let desde = $state(0);            // «Limpiar» solo esconde lo anterior (el registro del PC no se borra)

  const IMPORTANTES = new Set(['titulo', 'resultado', 'aviso', 'error']);
  const lineas = $derived.by(() => {
    const todas = tienda.registro.filter((l) => l.id > desde);
    if (filtro === 'importante') return todas.filter((l) => IMPORTANTES.has(l.nivel));
    if (filtro === 'pensamiento') return todas.filter((l) => l.nivel !== 'info' && l.nivel !== 'nota');
    return todas;
  });
  const visibles = $derived(lineas.slice(-500));

  $effect(() => {
    visibles.length;
    if (pegado) tick().then(() => caja?.scrollTo({ top: caja.scrollHeight }));
  });

  function alDesplazar() {
    if (!caja) return;
    pegado = caja.scrollHeight - caja.scrollTop - caja.clientHeight < 40;
  }

  async function copiar() {
    const texto = lineas.map((l) => `[${l.hora}] ${l.texto}`).join('\n');
    try {
      await navigator.clipboard.writeText(texto);
      tienda.avisar('ok', 'Registro copiado');
    } catch {
      tienda.avisar('aviso', 'No se pudo copiar', 'Tu navegador no deja usar el portapapeles aquí.');
    }
  }

  function limpiar() {
    desde = tienda.registro.at(-1)?.id ?? 0;
  }

  function clase(l: Linea) {
    return `l-${l.nivel}`;
  }
</script>

<section class="registro">
  <div class="barra">
    <h3>Registro</h3>
    <Segmentado tam="s" bind:valor={filtro} etiqueta="Filtro del registro"
      opciones={[{ valor: 'todo', etiqueta: 'Todo' }, { valor: 'pensamiento', etiqueta: 'Pasos' }, { valor: 'importante', etiqueta: 'Importante' }]} />
    <div class="botones">
      <button onclick={limpiar} title="Limpiar la vista" aria-label="Limpiar la vista"><Trash size={15} /></button>
      <button onclick={copiar} title="Copiar" aria-label="Copiar el registro"><Copy size={15} /></button>
    </div>
  </div>
  <div class="lineas mono" bind:this={caja} onscroll={alDesplazar} style:height={alto} role="log" aria-live="off">
    {#each visibles as l (l.id)}
      <div class="linea {clase(l)}"><span class="hora">{l.hora}</span><span class="texto">{l.texto}</span></div>
    {:else}
      <p class="vacio">Aquí verás paso a paso lo que hace.</p>
    {/each}
  </div>
  {#if !pegado}
    <button class="abajo" onclick={() => { pegado = true; caja?.scrollTo({ top: caja.scrollHeight, behavior: 'smooth' }); }}>
      <ArrowDown size={14} /> Ir al final
    </button>
  {/if}
</section>

<style>
  .registro {
    position: relative; display: flex; flex-direction: column; min-height: 0; border-radius: var(--radio-l);
    background: var(--superficie); border: 1px solid var(--borde); box-shadow: var(--sombra); overflow: hidden;
  }
  .barra { display: flex; align-items: center; gap: 12px; padding: 12px 12px 12px 18px; border-bottom: 1px solid var(--borde); flex-wrap: wrap; }
  .botones { margin-left: auto; display: flex; gap: 2px; }
  .botones button {
    display: grid; place-items: center; width: 32px; height: 32px; border: 0; border-radius: 9px; background: none;
    color: var(--texto-3); transition: background var(--rapido), color var(--rapido);
  }
  .botones button:hover { background: var(--superficie-2); color: var(--texto); }
  .lineas { flex: 1; min-height: 160px; overflow: auto; padding: 10px 6px 14px; font-size: 12.5px; line-height: 1.55; }
  .linea { display: flex; gap: 12px; padding: 2px 12px; border-radius: 6px; }
  .linea:hover { background: rgba(255, 255, 255, 0.025); }
  .hora { flex: none; color: var(--texto-3); opacity: 0.8; }
  .texto { white-space: pre-wrap; overflow-wrap: anywhere; color: var(--texto-2); }
  .l-titulo .texto { color: var(--texto); font-weight: 600; }
  .l-accion .texto { color: var(--acento); }
  .l-pensamiento .texto { color: #b9a6f8; font-style: italic; }
  .l-resultado .texto { color: var(--ok); }
  .l-aviso .texto { color: var(--aviso); }
  .l-error .texto { color: var(--error); }
  .l-nota .texto { color: var(--texto-3); }
  .vacio { padding: 26px 12px; color: var(--texto-3); font-family: var(--letra); font-size: 14px; text-align: center; }
  .abajo {
    position: absolute; bottom: 12px; left: 50%; translate: -50% 0; display: inline-flex; align-items: center;
    gap: 6px; padding: 6px 12px; border-radius: 99px; border: 1px solid var(--borde-2); background: var(--superficie-3);
    color: var(--texto); font-size: 12.5px; box-shadow: var(--sombra); animation: aparecer var(--rapido) both;
  }
</style>
