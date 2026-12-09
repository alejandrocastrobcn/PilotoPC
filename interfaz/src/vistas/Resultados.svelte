<script lang="ts">
  import { FileText, Copy, Download, FolderOpen, ArrowLeft, RefreshCw, ScrollText } from '@lucide/svelte';
  import { tienda } from '../lib/tienda.svelte';
  import { rutas } from '../lib/rutas.svelte';
  import { MODOS, NOMBRE_MODO } from '../lib/textos';
  import { get, post } from '../lib/api';
  import { bytes, haceCuanto } from '../lib/formato';
  import Boton from '../lib/ui/Boton.svelte';
  import Vacio from '../lib/ui/Vacio.svelte';

  interface Archivo { nombre: string; bytes: number; fecha: number }
  let archivos = $state<Archivo[]>([]);
  let cargando = $state(true);
  let texto = $state<string | null>(null);
  let leyendo = $state(false);
  let error = $state<string | null>(null);

  const elegido = $derived(rutas.sub || null);

  async function cargar() {
    cargando = true;
    try {
      archivos = (await get<{ archivos: Archivo[] }>('/api/resultados')).archivos;
    } catch (e) {
      tienda.avisar('error', (e as Error).message);
    } finally {
      cargando = false;
    }
  }

  async function leer(nombre: string) {
    leyendo = true;
    error = null;
    texto = null;
    try {
      texto = (await get<{ texto: string }>(`/api/resultados/${encodeURIComponent(nombre)}`)).texto;
    } catch (e) {
      error = (e as Error).message;
    } finally {
      leyendo = false;
    }
  }

  $effect(() => { cargar(); });
  $effect(() => { if (elegido) leer(elegido); else texto = null; });
  // al terminar una tarea con resultados, refrescar la lista
  $effect(() => { if (tienda.ultimoFin?.archivo) cargar(); });

  function partes(nombre: string) {
    const m = nombre.match(/^(\d{4})-(\d{2})-(\d{2})_(\d{2})-(\d{2})-(\d{2})_(\w+)\.txt$/);
    if (!m) return { titulo: nombre.replace(/\.txt$/, ''), modo: '' };
    const d = new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]);
    const titulo = d.toLocaleString('es-ES', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    return { titulo: titulo.charAt(0).toUpperCase() + titulo.slice(1), modo: m[7] };
  }
  const icono = (modo: string) => MODOS.find((x) => x.valor === modo)?.icono ?? FileText;

  async function copiar() {
    if (!texto) return;
    try {
      await navigator.clipboard.writeText(texto);
      tienda.avisar('ok', 'Copiado');
    } catch {
      tienda.avisar('aviso', 'No se pudo copiar');
    }
  }
  function descargar() {
    if (!texto || !elegido) return;
    const url = URL.createObjectURL(new Blob([texto], { type: 'text/plain;charset=utf-8' }));
    const a = Object.assign(document.createElement('a'), { href: url, download: elegido });
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }
</script>

<div class="pagina" class:leyendo-movil={!!elegido}>
  <header class="cabeza">
    <div>
      <h1>Resultados</h1>
      <p class="secundario">Lo que ha ido apuntando en cada tarea.</p>
    </div>
    <div class="fila">
      {#if tienda.esLocal}
        <Boton variante="fantasma" icono={FolderOpen} onclick={() => tienda.hacer('POST', '/api/abrir', { que: 'resultados' })}>Abrir carpeta</Boton>
      {/if}
      <Boton variante="fantasma" icono={RefreshCw} titulo="Actualizar" aria-label="Actualizar" cargando={cargando} onclick={cargar} />
    </div>
  </header>

  {#if !cargando && !archivos.length}
    <Vacio icono={ScrollText} titulo="Todavía no hay resultados"
      texto="Cuando una tarea encuentre algo (un dato, una lista, un resumen…) lo guardará aquí." />
  {:else}
    <div class="dos">
      <ul class="lista" aria-label="Resultados guardados">
        {#each archivos as a (a.nombre)}
          {@const p = partes(a.nombre)}
          {@const Icono = icono(p.modo)}
          <li>
            <a href="#/resultados/{encodeURIComponent(a.nombre)}" class:activo={elegido === a.nombre}>
              <span class="icono"><Icono size={16} /></span>
              <span class="texto">
                <strong>{p.titulo}</strong>
                <span class="terciario diminuto">{NOMBRE_MODO[p.modo] ?? 'Resultado'} · {bytes(a.bytes)} · {haceCuanto(a.fecha)}</span>
              </span>
            </a>
          </li>
        {/each}
      </ul>

      <section class="lector">
        {#if elegido}
          <div class="barra">
            <a class="volver" href="#/resultados" aria-label="Volver"><ArrowLeft size={18} /></a>
            <h3>{partes(elegido).titulo}</h3>
            <div class="fila">
              <Boton tam="s" variante="fantasma" icono={Copy} titulo="Copiar" aria-label="Copiar" onclick={copiar} deshabilitado={!texto} />
              <Boton tam="s" variante="fantasma" icono={Download} titulo="Descargar" aria-label="Descargar" onclick={descargar} deshabilitado={!texto} />
            </div>
          </div>
          {#if leyendo}
            <p class="terciario centro">Abriendo…</p>
          {:else if error}
            <p class="error centro">{error}</p>
          {:else}
            <pre class="contenido">{texto}</pre>
          {/if}
        {:else}
          <div class="nada terciario"><FileText size={28} strokeWidth={1.5} /><p>Elige un resultado para leerlo.</p></div>
        {/if}
      </section>
    </div>
  {/if}
</div>

<style>
  .pagina { display: flex; flex-direction: column; gap: 22px; max-width: 1240px; margin: 0 auto; height: 100%; min-height: 0; }
  .cabeza { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
  .cabeza p { margin-top: 6px; }
  .dos { display: grid; grid-template-columns: 340px minmax(0, 1fr); gap: 18px; min-height: 0; flex: 1; }
  .lista {
    list-style: none; margin: 0; padding: 6px; display: flex; flex-direction: column; gap: 2px; overflow: auto;
    border-radius: var(--radio-l); background: var(--superficie); border: 1px solid var(--borde); max-height: calc(100vh - 190px);
  }
  .lista a {
    display: flex; align-items: center; gap: 12px; padding: 10px; border-radius: 12px; color: var(--texto); text-decoration: none;
    transition: background var(--rapido);
  }
  .lista a:hover { background: var(--superficie-2); }
  .lista a.activo { background: var(--acento-suave); box-shadow: inset 0 0 0 1px rgba(34, 211, 238, 0.25); }
  .icono {
    flex: none; display: grid; place-items: center; width: 34px; height: 34px; border-radius: 10px; background: var(--superficie-3);
    color: var(--texto-2);
  }
  .activo .icono { color: var(--acento); }
  .texto { min-width: 0; display: flex; flex-direction: column; gap: 1px; }
  .texto strong { font-weight: 560; font-size: 14px; }
  .lector {
    display: flex; flex-direction: column; min-height: 320px; max-height: calc(100vh - 190px); border-radius: var(--radio-l);
    background: var(--superficie); border: 1px solid var(--borde); box-shadow: var(--sombra); overflow: hidden;
  }
  .barra { display: flex; align-items: center; gap: 10px; padding: 10px 10px 10px 18px; border-bottom: 1px solid var(--borde); }
  .barra h3 { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .volver { display: none; place-items: center; width: 34px; height: 34px; margin-left: -8px; border-radius: 10px; color: var(--texto); }
  .contenido {
    flex: 1; margin: 0; padding: 18px 20px 24px; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere;
    font-family: var(--mono); font-size: 13px; line-height: 1.6; color: var(--texto);
  }
  .nada { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; font-size: 14px; }
  .centro { padding: 30px; text-align: center; }
  .error { color: var(--error); }
  @media (max-width: 860px) {
    .dos { grid-template-columns: 1fr; }
    .lista, .lector { max-height: none; }
    .volver { display: grid; }
    .leyendo-movil .lista, .leyendo-movil .cabeza { display: none; }
    .pagina:not(.leyendo-movil) .lector { display: none; }
  }
</style>
