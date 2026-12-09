<script lang="ts">
  import { Check, Lock } from '@lucide/svelte';
  import { tienda } from '../../lib/tienda.svelte';
  import { CAMPOS, ENCENDER_SOLO_EN_PC } from '../../lib/textos';
  import Interruptor from '../../lib/ui/Interruptor.svelte';
  import Selector from '../../lib/ui/Selector.svelte';
  import Campo from '../../lib/ui/Campo.svelte';

  let { id }: { id: string } = $props();

  const seccion = $derived(id.split('.')[0]);
  const clave = $derived(id.split('.')[1]);
  const info = $derived(CAMPOS[id] ?? { etiqueta: clave });
  const tipo = $derived(tienda.config?.esquema?.[seccion]?.[clave]);
  const actual = $derived(tienda.config?.valores?.[seccion]?.[clave]);
  const bloqueado = $derived(!tienda.esLocal && (!!tienda.config?.solo_local.includes(id) || (ENCENDER_SOLO_EN_PC.has(id) && !actual)));

  let borrador = $state<string | number>('');
  let enfocado = false;
  let error = $state<string | null>(null);
  let guardado = $state(false);
  let guardando = $state(false);
  let temporizador: ReturnType<typeof setTimeout>;

  // el valor del PC manda, salvo mientras lo estás escribiendo
  $effect(() => {
    const v = actual;
    if (!enfocado) borrador = v ?? '';
  });

  async function guardar(v: unknown) {
    if (v === actual) return;
    guardando = true;
    error = await tienda.cambiarAjuste(seccion, clave, v);
    guardando = false;
    if (!error) {
      guardado = true;
      clearTimeout(temporizador);
      temporizador = setTimeout(() => (guardado = false), 1600);
    } else {
      borrador = actual ?? '';
    }
  }

  const opciones = $derived.by(() => {
    if (id === 'escritorio.monitor' && tienda.sistema?.monitores?.length) {
      return tienda.sistema.monitores.map((m, i) => ({
        valor: String(i + 1), etiqueta: `Pantalla ${i + 1}${i === 0 ? ' (principal)' : ''} · ${m.ancho}×${m.alto}`,
      }));
    }
    if (tipo?.tipo !== 'opcion') return [];
    return tipo.valores.map((v) => ({ valor: v, etiqueta: info.opciones?.[v] ?? v }));
  });
  const ayuda = $derived(bloqueado ? (ENCENDER_SOLO_EN_PC.has(id) ? 'Solo se puede activar desde la ventana del PC.' : 'Solo se puede cambiar desde la ventana del PC.') : info.ayuda);
</script>

{#if tipo}
  <div class="ajuste" class:con-error={!!error}>
    {#if tipo.tipo === 'bool'}
      <Interruptor activo={!!actual} etiqueta={info.etiqueta} {ayuda} deshabilitado={bloqueado || guardando} alCambiar={(v) => guardar(v)} />
    {:else if opciones.length || tipo.tipo === 'entero' || tipo.tipo === 'real'}
      <div class="fila-ajuste">
        <div class="texto">
          <span class="etiqueta">{info.etiqueta}</span>
          {#if error}<span class="error">{error}</span>{:else if ayuda}<span class="ayuda">{ayuda}</span>{/if}
        </div>
        <div class="control" class:numero={!opciones.length}>
          {#if opciones.length}
            <Selector valor={String(actual ?? '')} {opciones} deshabilitado={bloqueado}
              alCambiar={(v) => guardar(tipo.tipo === 'opcion' ? v : Number(v))} />
          {:else if tipo.tipo === 'entero' || tipo.tipo === 'real'}
            <Campo tipo="number" min={tipo.min} max={tipo.max} paso={tipo.tipo === 'real' ? 'any' : 1}
              sufijo={info.sufijo} bind:valor={borrador} deshabilitado={bloqueado} aria-label={info.etiqueta}
              onfocus={() => (enfocado = true)} onblur={() => (enfocado = false)}
              alConfirmar={(v) => guardar(v === '' ? actual : Number(v))} />
          {/if}
        </div>
      </div>
    {:else}
      <Campo etiqueta={info.etiqueta} {ayuda} tipo={tipo.tipo === 'secreto' ? 'password' : 'text'} bind:valor={borrador}
        deshabilitado={bloqueado} {error} sufijo={info.sufijo} marcador={info.marcador}
        onfocus={() => (enfocado = true)} onblur={() => (enfocado = false)}
        alConfirmar={(v) => guardar(v)} />
    {/if}
    <span class="marca" aria-hidden="true">
      {#if bloqueado}<Lock size={13} />{:else if guardado}<span class="ok"><Check size={14} strokeWidth={2.6} /></span>{/if}
    </span>
    {#if error && tipo.tipo === 'bool'}<p class="error">{error}</p>{/if}
  </div>
{/if}

<style>
  .ajuste { position: relative; padding: 14px 0; }
  .ajuste + :global(.ajuste) { border-top: 1px solid var(--borde); }
  .marca { position: absolute; top: 14px; right: -26px; color: var(--texto-3); }
  .ok { display: grid; place-items: center; color: var(--ok); animation: aparecer var(--rapido) both; }
  .error { color: var(--error); font-size: 12.5px; margin-top: 6px; }
  .fila-ajuste { display: flex; align-items: center; gap: 20px; }
  .fila-ajuste .texto { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
  .fila-ajuste .etiqueta { font-weight: 520; font-size: 14.5px; }
  .fila-ajuste .ayuda { color: var(--texto-3); font-size: 12.5px; line-height: 1.4; }
  .fila-ajuste .error { margin: 0; }
  .control { flex: none; width: 250px; }
  .control.numero { width: 150px; }
  @media (max-width: 560px) {
    .fila-ajuste { flex-direction: column; align-items: stretch; gap: 10px; }
    .control, .control.numero { width: 100%; }
  }
  @media (max-width: 900px) { .marca { right: 0; top: -4px; } }
</style>
