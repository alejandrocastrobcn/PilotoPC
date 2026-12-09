<script lang="ts">
  import { Clapperboard, Save, Trash, Play } from '@lucide/svelte';
  import { tienda, type Macro } from '../../lib/tienda.svelte';
  import { borrar, post } from '../../lib/api';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Boton from '../../lib/ui/Boton.svelte';
  import Campo from '../../lib/ui/Campo.svelte';

  let abierta = $state(false);
  let nombre = $state('');
  let guardando = $state(false);
  let error = $state<string | null>(null);
  let visto = '';

  const g = $derived(tienda.grabacion);
  const mia = $derived(!!g && (g.donde === 'remoto' || tienda.esLocal));

  $effect(() => {
    if (!g || !mia) return;
    if (g.estado === 'lista' && g.id && g.id !== visto) {
      visto = g.id;
      const f = new Date();
      nombre = `Macro del ${f.toLocaleDateString('es-ES', { day: 'numeric', month: 'short' })} a las ${f.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })}`;
      error = null;
      abierta = true;
    } else if (g.estado === 'error') {
      tienda.avisar('error', 'No se pudo grabar', g.error);
      tienda.grabacion = null;
    }
  });

  async function guardar(yReproducir = false) {
    if (!g?.id) return;
    guardando = true;
    error = null;
    try {
      const r = await post<{ macro: Macro }>('/api/macros', { nombre: nombre.trim() || 'Macro', grabacion: g.id });
      tienda.macros = [...tienda.macros.filter((m) => m.id !== r.macro.id), r.macro];
      tienda.grabacion = null;
      abierta = false;
      tienda.avisar('ok', 'Macro guardada', r.macro.nombre);
      if (yReproducir) await tienda.hacer('POST', `/api/macros/${r.macro.id}/reproducir`, {});
    } catch (e) {
      error = (e as Error).message;
    } finally {
      guardando = false;
    }
  }

  async function descartar() {
    if (g?.id) await borrar(`/api/macros/grabacion/${g.id}`).catch(() => {});
    tienda.grabacion = null;
    abierta = false;
  }
</script>

<Hoja bind:abierta titulo="¿Guardar la macro?" ancho={460} alCerrar={() => { if (tienda.grabacion?.estado === 'lista') descartar(); }}
  subtitulo={g?.estado === 'lista' ? `${g.pasos} pasos · ${g.segundos} s${g.lleno ? ' · era muy larga: se guardó hasta el límite' : ''}` : undefined}>
  <form class="columna" onsubmit={(e) => { e.preventDefault(); guardar(); }}>
    <div class="cabeza"><span class="icono"><Clapperboard size={20} /></span><p class="secundario pequeno">Podrás repetirla desde Tareas › Macros, con un botón rápido o programarla.</p></div>
    <!-- svelte-ignore a11y_autofocus -->
    <Campo etiqueta="Nombre" bind:valor={nombre} maxlength={80} autofocus />
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  </form>
  {#snippet pie()}
    <Boton variante="fantasma" icono={Trash} onclick={descartar}>Descartar</Boton>
    <span style="flex: 1"></span>
    <Boton icono={Play} deshabilitado={guardando} onclick={() => guardar(true)}>Guardar y probar</Boton>
    <Boton variante="primario" icono={Save} cargando={guardando} onclick={() => guardar()}>Guardar</Boton>
  {/snippet}
</Hoja>

<style>
  .cabeza { display: flex; align-items: center; gap: 12px; }
  .icono { flex: none; display: grid; place-items: center; width: 42px; height: 42px; border-radius: 13px; background: rgba(139, 92, 246, 0.18); color: #a78bfa; }
  .error { color: var(--error); font-size: 13.5px; }
</style>
