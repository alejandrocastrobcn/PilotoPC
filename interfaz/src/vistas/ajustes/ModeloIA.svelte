<script lang="ts">
  import { Download, RefreshCw, Check, Sparkles, HardDrive } from '@lucide/svelte';
  import { tienda } from '../../lib/tienda.svelte';
  import { get, post } from '../../lib/api';
  import Boton from '../../lib/ui/Boton.svelte';
  import Selector from '../../lib/ui/Selector.svelte';
  import Campo from '../../lib/ui/Campo.svelte';
  import Punto from '../../lib/ui/Punto.svelte';

  interface Info { instalados: string[]; sugeridos: string[]; actual: string; texto: string }
  let info = $state<Info | null>(null);
  let otro = $state('');
  let comprobando = $state(false);

  const m = $derived(tienda.estado.modelo);
  const prog = $derived(m.progreso);
  const bloqueado = $derived(!tienda.esLocal && !!tienda.config?.solo_local.includes('llm.modelo'));

  async function cargar() {
    try {
      info = await get<Info>('/api/modelos');
    } catch { /* el aviso ya sale en el estado del modelo */ }
  }
  $effect(() => { cargar(); });
  // al terminar una descarga o cambiar el estado, refrescar la lista
  let antes = false;
  $effect(() => {
    const d = m.descargando;
    const ok = m.ok;
    if ((antes && !d) || ok !== null) cargar();
    antes = d;
  });

  const instalados = $derived(info?.instalados ?? []);
  const opciones = $derived.by(() => {
    const lista = [...instalados];
    const actual = tienda.config?.valores?.llm?.modelo;
    if (actual && !lista.includes(actual)) lista.unshift(actual);
    return lista.map((n) => ({ valor: n, etiqueta: instalados.includes(n) ? n : `${n} (sin descargar)` }));
  });
  const sugeridos = $derived((info?.sugeridos ?? []).filter((s) => !instalados.includes(s)).slice(0, 5));

  async function elegir(v: string) {
    const e = await tienda.cambiarAjuste('llm', 'modelo', v);
    if (e) tienda.avisar('error', 'No se pudo cambiar el modelo', e);
    else tienda.avisar('ok', 'Modelo cambiado', v);
  }
  async function descargar(nombre?: string) {
    await tienda.hacer('POST', '/api/modelo/descargar', nombre ? { nombres: [nombre] } : {});
  }
  async function comprobar() {
    comprobando = true;
    try { await post('/api/modelo/comprobar'); } catch { /* nada */ }
    setTimeout(() => (comprobando = false), 1500);
  }
  const RECOMENDADO = 'qwen3-vl:8b-instruct';
</script>

<div class="modelo">
  <div class="estado" class:ok={m.ok === true} class:mal={m.ok === false}>
    <div class="cabeza">
      <Punto estado={m.descargando ? 'aviso' : m.ok ? 'ok' : m.ok === false ? 'error' : 'apagado'} latido={m.descargando || m.ok === null} />
      <strong>{m.descargando ? 'Descargando…' : m.ok ? 'IA lista' : m.ok === false ? 'La IA no está lista' : 'Comprobando…'}</strong>
      <Boton tam="s" variante="fantasma" icono={RefreshCw} cargando={comprobando} onclick={comprobar}>Comprobar</Boton>
    </div>
    <p class="secundario pequeno">{m.texto}</p>
    {#if m.descargando && prog}
      <div class="progreso">
        <div class="barra"><span style="width: {prog.pct}%"></span></div>
        <span class="numeros pequeno">{prog.modelo} · {Math.round(prog.pct)} %{prog.gb ? ` de ${prog.gb.toFixed(1)} GB` : ''}</span>
      </div>
    {/if}
  </div>

  <div class="campo-modelo">
    <Selector etiqueta="Modelo principal" valor={tienda.config?.valores?.llm?.modelo ?? ''} opciones={opciones}
      ayuda="El que mira la pantalla (necesita visión). Los que tienes descargados en este PC." deshabilitado={bloqueado || !opciones.length}
      alCambiar={elegir} />
  </div>

  {#if sugeridos.length}
    <div class="sugeridos">
      <span class="titulo">Descargar otro modelo</span>
      {#each sugeridos as s}
        <div class="sugerido">
          <HardDrive size={15} />
          <span class="mono">{s}</span>
          {#if s === RECOMENDADO}<span class="insignia"><Sparkles size={11} /> Recomendado</span>{/if}
          <Boton tam="s" variante="fantasma" icono={Download} deshabilitado={m.descargando} onclick={() => descargar(s)}>Descargar</Boton>
        </div>
      {/each}
      <form class="otro" onsubmit={(e) => { e.preventDefault(); if (otro.trim()) { descargar(otro.trim()); otro = ''; } }}>
        <Campo marcador="Otro: nombre:etiqueta de ollama.com" bind:valor={otro} aria-label="Otro modelo" />
        <Boton tipo="submit" icono={Download} deshabilitado={!otro.trim() || m.descargando}>Descargar</Boton>
      </form>
    </div>
  {:else if instalados.length}
    <p class="terciario pequeno lista-ok"><Check size={14} /> Tienes todos los modelos recomendados.</p>
  {/if}
</div>

<style>
  .modelo { display: flex; flex-direction: column; gap: 18px; padding-bottom: 6px; }
  .estado {
    display: flex; flex-direction: column; gap: 8px; padding: 14px 16px; border-radius: var(--radio); background: var(--fondo-2);
    border: 1px solid var(--borde);
  }
  .estado.ok { border-color: rgba(52, 211, 153, 0.22); }
  .estado.mal { border-color: rgba(248, 113, 113, 0.25); }
  .cabeza { display: flex; align-items: center; gap: 10px; }
  .cabeza :global(button) { margin-left: auto; }
  .progreso { display: flex; flex-direction: column; gap: 6px; }
  .barra { height: 6px; border-radius: 99px; background: var(--superficie-3); overflow: hidden; }
  .barra span { display: block; height: 100%; background: var(--degradado); border-radius: inherit; transition: width 500ms; box-shadow: 0 0 12px rgba(34, 211, 238, 0.5); }
  .sugeridos { display: flex; flex-direction: column; gap: 4px; }
  .titulo { font-weight: 520; font-size: 14px; margin-bottom: 4px; }
  .sugerido { display: flex; align-items: center; gap: 10px; padding: 6px 4px 6px 8px; border-radius: 10px; color: var(--texto-2); }
  .sugerido:hover { background: var(--superficie-2); }
  .sugerido .mono { font-size: 13px; color: var(--texto); }
  .sugerido :global(button) { margin-left: auto; }
  .insignia {
    display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px; border-radius: 99px; font-size: 11px; font-weight: 600;
    background: var(--acento-suave); color: var(--acento);
  }
  .otro { display: flex; gap: 8px; margin-top: 8px; align-items: flex-start; }
  .otro :global(.campo) { flex: 1; }
  .lista-ok { display: flex; align-items: center; gap: 6px; }
</style>
