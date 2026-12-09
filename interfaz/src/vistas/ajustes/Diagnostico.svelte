<script lang="ts">
  import { Stethoscope, CircleCheck, TriangleExclamationPoint, CircleExclamationPoint, Info, FolderOpen } from '@lucide/svelte';
  import { tienda } from '../../lib/tienda.svelte';
  import { get, post } from '../../lib/api';
  import Boton from '../../lib/ui/Boton.svelte';

  interface Resultado { parte: string; estado: 'ok' | 'aviso' | 'error' | 'info'; texto: string }
  let informe = $state<{ fecha: string | null; resultados: Resultado[] } | null>(null);
  const ICONOS = { ok: CircleCheck, aviso: TriangleExclamationPoint, error: CircleExclamationPoint, info: Info };
  const activo = $derived(tienda.estado.diagnosticando);

  async function cargar() {
    try { informe = await get('/api/diagnostico'); } catch { /* nada */ }
  }
  $effect(() => { cargar(); });
  let antes = false;
  $effect(() => {
    const a = activo;
    if (antes && !a) cargar();
    antes = a;
  });

  async function lanzar() {
    try {
      await post('/api/diagnostico');
    } catch (e) {
      tienda.avisar('aviso', (e as Error).message);
    }
  }
  const cuenta = $derived.by(() => {
    const r = informe?.resultados ?? [];
    return { ok: r.filter((x) => x.estado === 'ok').length, aviso: r.filter((x) => x.estado === 'aviso').length, error: r.filter((x) => x.estado === 'error').length };
  });
  const fecha = $derived(informe?.fecha ? new Date(informe.fecha).toLocaleString('es-ES', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : null);
</script>

<div class="diag">
  <div class="cabeza">
    <div class="icono" class:girando={activo}><Stethoscope size={22} /></div>
    <div class="texto">
      <strong>{activo ? 'Revisando todo…' : 'Revisión completa'}</strong>
      <span class="secundario pequeno">
        {#if activo}Mira el registro en Inicio para verlo en directo.
        {:else if fecha}Última: {fecha} · {cuenta.ok} bien{cuenta.aviso ? ` · ${cuenta.aviso} avisos` : ''}{cuenta.error ? ` · ${cuenta.error} fallos` : ''}
        {:else}Comprueba la IA, la pantalla, el navegador, la red… y arregla sola lo que pueda.{/if}
      </span>
    </div>
    <Boton variante="primario" cargando={activo} deshabilitado={tienda.ocupado} onclick={lanzar}>{activo ? 'Revisando' : 'Revisar ahora'}</Boton>
  </div>

  {#if informe?.resultados?.length}
    <ul class="resultados">
      {#each informe.resultados as r}
        {@const Icono = ICONOS[r.estado] ?? Info}
        <li class={r.estado}>
          <Icono size={17} />
          <div><strong>{r.parte}</strong><p>{r.texto}</p></div>
        </li>
      {/each}
    </ul>
  {/if}
  {#if tienda.esLocal}
    <div><Boton tam="s" variante="fantasma" icono={FolderOpen} onclick={() => tienda.hacer('POST', '/api/abrir', { que: 'registros' })}>Abrir carpeta de registros</Boton></div>
  {/if}
</div>

<style>
  .diag { display: flex; flex-direction: column; gap: 16px; padding: 6px 0; }
  .cabeza { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
  .icono { display: grid; place-items: center; width: 46px; height: 46px; border-radius: 14px; background: var(--acento-suave); color: var(--acento); }
  .girando { animation: latido 1.2s ease-in-out infinite; }
  .texto { flex: 1; min-width: 200px; display: flex; flex-direction: column; gap: 2px; }
  .resultados { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  .resultados li { display: flex; gap: 12px; padding: 11px 2px; border-top: 1px solid var(--borde); }
  .resultados li > :global(svg) { flex: none; margin-top: 2px; }
  .resultados strong { font-size: 14px; font-weight: 560; }
  .resultados p { color: var(--texto-2); font-size: 13.5px; line-height: 1.45; overflow-wrap: anywhere; }
  .ok > :global(svg) { color: var(--ok); }
  .aviso > :global(svg) { color: var(--aviso); }
  .error > :global(svg) { color: var(--error); }
  .info > :global(svg) { color: var(--texto-3); }
</style>
