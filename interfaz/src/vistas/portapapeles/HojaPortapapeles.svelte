<script lang="ts">
  import { untrack } from 'svelte';
  import { Copy, RefreshCw, Download, Send, ClipboardPaste, ImageUp, Monitor, Smartphone, FileText, Image as IconoImagen, Files, X } from '@lucide/svelte';
  import { tienda, type EntradaPortapapeles } from '../../lib/tienda.svelte';
  import { get, post, ErrorApi } from '../../lib/api';
  import { descargar, imagenConLlave } from '../../lib/archivos.svelte';
  import { copiarTexto, copiarImagen, leerDeAqui, aPng } from '../../lib/portapapeles';
  import { bytes, haceCuanto } from '../../lib/formato';
  import { juntar } from '../../lib/voz.svelte';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Boton from '../../lib/ui/Boton.svelte';
  import Interruptor from '../../lib/ui/Interruptor.svelte';
  import BotonMicro from '../../lib/ui/BotonMicro.svelte';

  let actual = $state<EntradaPortapapeles | null>(null);
  let historial = $state<EntradaPortapapeles[]>([]);
  let imagenes = $state<Record<string, string>>({});
  let cargando = $state(false);
  let error = $state<string | null>(null);
  let texto = $state('');
  let imagen = $state<string | null>(null);     // data URL para enviar
  let pegar = $state(false);
  let enviando = $state(false);
  let parcial = $state('');
  let selector: HTMLInputElement | undefined = $state();

  async function cargar() {
    cargando = true;
    try {
      const [a, h] = await Promise.all([
        get<{ actual: EntradaPortapapeles }>('/api/portapapeles'),
        get<{ historial: EntradaPortapapeles[] }>('/api/portapapeles/historial'),
      ]);
      actual = a.actual;
      historial = h.historial.slice().reverse();
      error = null;
      for (const e of [a.actual, ...h.historial]) {
        if (e.url && !imagenes[e.url]) imagenConLlave(e.url).then((u) => (imagenes = { ...imagenes, [e.url!]: u })).catch(() => {});
      }
    } catch (e) {
      error = (e as ErrorApi).message;
    } finally {
      cargando = false;
    }
  }

  $effect(() => {
    if (tienda.hojaPortapapeles) untrack(() => cargar());
  });
  // si se copia algo en el PC con la hoja abierta, se ve al momento
  $effect(() => {
    const c = tienda.copiadoEnPC;
    if (c && untrack(() => tienda.hojaPortapapeles)) untrack(() => cargar());
  });

  async function copiarAqui(e: EntradaPortapapeles) {
    let ok = false;
    if (e.tipo === 'texto' && e.texto) ok = await copiarTexto(e.texto);
    else if (e.tipo === 'imagen' && e.url) ok = await copiarImagen(e.url);
    tienda.avisar(ok ? 'ok' : 'aviso', ok ? 'Copiado en este dispositivo' : 'Este navegador no me deja copiarlo',
      ok ? undefined : e.tipo === 'imagen' ? 'Mantén pulsada la imagen y elige «Copiar» o «Guardar».' : undefined, 2500);
  }

  async function guardarImagen(e: EntradaPortapapeles) {
    if (!e.url) return;
    const u = await imagenConLlave(e.url);
    const a = document.createElement('a');
    a.href = u;
    a.download = `Portapapeles ${new Date((e.ts ?? Date.now() / 1000) * 1000).toLocaleString('es-ES').replace(/[/:]/g, '-')}.png`;
    a.click();
  }

  async function bajar(e: EntradaPortapapeles, n: number) {
    try {
      await descargar({ portapapeles: e.id!, n });
    } catch (err) {
      tienda.avisar('error', (err as Error).message);
    }
  }

  async function pegarDeAqui() {
    try {
      const r = await leerDeAqui();
      if (!r) return tienda.avisar('info', 'Tu portapapeles está vacío');
      if ('texto' in r) {
        texto = r.texto;
        imagen = null;
      } else {
        imagen = r.imagen;
        texto = '';
      }
    } catch (e) {
      tienda.avisar('aviso', 'No puedo leer tu portapapeles', (e as Error).message, 6000);
    }
  }

  async function alPegar(e: ClipboardEvent) {
    const f = [...(e.clipboardData?.files ?? [])].find((x) => x.type.startsWith('image/'));
    if (f) {
      e.preventDefault();
      imagen = await aPng(f);
      texto = '';
    }
  }

  async function elegirImagen(lista: FileList | null) {
    const f = lista?.[0];
    if (!f) return;
    try {
      imagen = await aPng(f);
      texto = '';
    } catch {
      tienda.avisar('error', 'Esa imagen no se puede leer.');
    }
  }

  async function enviar() {
    if (!texto && !imagen) return;
    enviando = true;
    try {
      const r = await post<{ pegado: boolean; aviso?: string }>('/api/portapapeles', { ...(imagen ? { imagen } : { texto }), pegar });
      tienda.avisar(r.aviso ? 'aviso' : 'ok', r.pegado ? 'Pegado en el PC' : 'Copiado en el PC', r.aviso ?? (r.pegado ? undefined : 'Ya puedes pegarlo allí con Ctrl+V.'), 3000);
      texto = '';
      imagen = null;
      cargar();
    } catch (e) {
      tienda.avisar('error', (e as Error).message);
    } finally {
      enviando = false;
    }
  }

  async function reenviar(e: EntradaPortapapeles) {
    if (e.tipo !== 'texto' || !e.texto) return;
    const r = await tienda.hacer('POST', '/api/portapapeles', { texto: e.texto }, 'Copiado en el PC');
    if (r) cargar();
  }

  const deMovil = (e: EntradaPortapapeles) => e.origen && e.origen !== 'pc';
</script>

<Hoja bind:abierta={tienda.hojaPortapapeles} titulo="Portapapeles" subtitulo="Copia en un sitio y pega en el otro." ancho={560}>
  <div class="contenido">
    <section>
      <div class="titulo">
        <h3><Monitor size={16} /> En el PC ahora</h3>
        <Boton tam="s" variante="fantasma" icono={RefreshCw} cargando={cargando} titulo="Actualizar" onclick={cargar} />
      </div>
      {#if error}
        <p class="error">{error}</p>
      {:else if !actual}
        <div class="caja fantasma"></div>
      {:else if actual.tipo === 'texto'}
        <div class="caja">
          <pre>{actual.texto}</pre>
          {#if actual.recortado}<p class="terciario diminuto">(muy largo: solo el principio)</p>{/if}
          <div class="acciones"><Boton tam="s" variante="primario" icono={Copy} onclick={() => copiarAqui(actual!)}>Copiar aquí</Boton></div>
        </div>
      {:else if actual.tipo === 'imagen'}
        <div class="caja">
          {#if actual.grande}
            <p class="secundario pequeno">Una imagen enorme ({actual.ancho}×{actual.alto}): demasiado grande para pasarla.</p>
          {:else if actual.url && imagenes[actual.url]}
            <img src={imagenes[actual.url]} alt="Imagen copiada en el PC" />
          {:else}<div class="img-fantasma"></div>{/if}
          {#if !actual.grande}
            <div class="acciones">
              <Boton tam="s" variante="primario" icono={Copy} onclick={() => copiarAqui(actual!)}>Copiar aquí</Boton>
              <Boton tam="s" icono={Download} onclick={() => guardarImagen(actual!)}>Guardar</Boton>
            </div>
          {/if}
        </div>
      {:else if actual.tipo === 'archivos'}
        <ul class="caja archivos">
          {#each actual.archivos ?? [] as a, n (a.ruta)}
            <li>
              <FileText size={17} />
              <span class="nombre" title={a.nombre}>{a.nombre}</span>
              <span class="terciario diminuto">{a.carpeta ? 'Carpeta' : bytes(a.tam)}</span>
              {#if !a.carpeta}<Boton tam="s" icono={Download} titulo="Descargar {a.nombre}" onclick={() => bajar(actual!, n)} />{/if}
            </li>
          {/each}
        </ul>
      {:else}
        <p class="terciario pequeno vacio">El portapapeles del PC está vacío.</p>
      {/if}
    </section>

    <section>
      <div class="titulo"><h3><Smartphone size={16} /> Enviar al PC</h3></div>
      {#if imagen}
        <div class="caja">
          <img src={imagen} alt="Imagen para enviar" />
          <button class="quitar" onclick={() => (imagen = null)} aria-label="Quitar la imagen"><X size={15} /></button>
        </div>
      {:else}
        <div class="escribir">
          <textarea bind:value={texto} rows="3" placeholder={parcial || 'Escribe, pega o dicta aquí…'} onpaste={alPegar} maxlength="100000"></textarea>
          <div class="micro"><BotonMicro alTexto={(t) => (texto = juntar(texto, t))} bind:parcial /></div>
        </div>
      {/if}
      <div class="fila-botones">
        <Boton tam="s" variante="fantasma" icono={ClipboardPaste} onclick={pegarDeAqui}>Pegar de aquí</Boton>
        <Boton tam="s" variante="fantasma" icono={ImageUp} onclick={() => selector?.click()}>Imagen</Boton>
        <input bind:this={selector} type="file" accept="image/*" hidden onchange={(e) => elegirImagen((e.currentTarget as HTMLInputElement).files)} />
      </div>
      <Interruptor etiqueta="Y pegarlo en el PC" ayuda="Pulsa Ctrl+V allí donde esté el cursor." bind:activo={pegar} />
      <Boton variante="primario" ancho icono={Send} cargando={enviando} deshabilitado={!texto && !imagen} onclick={enviar}>
        {pegar ? 'Pegar en el PC' : 'Copiar en el PC'}
      </Boton>
    </section>

    {#if historial.length > 1}
      <section>
        <div class="titulo"><h3>Antes</h3></div>
        <ul class="historial">
          {#each historial.slice(1) as e (e.id)}
            <li>
              <span class="origen" title={deMovil(e) ? `Desde ${e.origen}` : 'Copiado en el PC'}>
                {#if deMovil(e)}<Smartphone size={14} />{:else}<Monitor size={14} />{/if}
              </span>
              {#if e.tipo === 'texto'}
                <span class="resumen solo-texto">{e.texto}</span>
              {:else if e.tipo === 'imagen'}
                <span class="resumen"><IconoImagen size={14} /> Imagen {e.ancho}×{e.alto}</span>
              {:else}
                <span class="resumen"><Files size={14} /> {e.archivos?.length} {e.archivos?.length === 1 ? 'archivo' : 'archivos'}</span>
              {/if}
              <span class="terciario diminuto cuando">{haceCuanto(e.ts)}</span>
              {#if e.tipo === 'texto' || (e.tipo === 'imagen' && !e.grande)}
                <Boton tam="s" variante="fantasma" icono={Copy} titulo="Copiar aquí" onclick={() => copiarAqui(e)} />
              {/if}
              {#if e.tipo === 'texto'}
                <Boton tam="s" variante="fantasma" icono={Send} titulo="Volver a copiarlo en el PC" onclick={() => reenviar(e)} />
              {/if}
            </li>
          {/each}
        </ul>
      </section>
    {/if}
  </div>
</Hoja>

<style>
  .contenido { display: flex; flex-direction: column; gap: 22px; }
  section { display: flex; flex-direction: column; gap: 10px; }
  .titulo { display: flex; align-items: center; justify-content: space-between; }
  h3 { display: flex; align-items: center; gap: 8px; font-size: 14px; color: var(--texto-2); }
  h3 :global(svg) { color: var(--acento); }
  .caja {
    position: relative; display: flex; flex-direction: column; gap: 10px; padding: 14px; border-radius: 14px;
    background: var(--fondo-2); border: 1px solid var(--borde);
  }
  .caja.fantasma { height: 90px; animation: latido 1.4s ease-in-out infinite; }
  pre { margin: 0; max-height: 200px; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; font-family: var(--letra); font-size: 14px; line-height: 1.5; }
  img { max-width: 100%; max-height: 260px; object-fit: contain; border-radius: 10px; align-self: center; background: repeating-conic-gradient(#1a1e27 0 25%, #14171f 0 50%) 0 0 / 16px 16px; }
  .img-fantasma { height: 160px; border-radius: 10px; background: var(--superficie-2); animation: latido 1.4s ease-in-out infinite; }
  .acciones { display: flex; gap: 8px; }
  .archivos { list-style: none; margin: 0; gap: 4px; padding: 8px; }
  .archivos li { display: flex; align-items: center; gap: 10px; padding: 4px 4px 4px 8px; }
  .archivos li :global(svg) { flex: none; color: var(--texto-3); }
  .nombre { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 14px; }
  .vacio { padding: 8px 2px; }
  .quitar { position: absolute; top: 8px; right: 8px; display: grid; place-items: center; width: 28px; height: 28px; border: 0; border-radius: 50%; background: rgba(0, 0, 0, 0.6); color: #fff; }
  .escribir { position: relative; }
  textarea {
    width: 100%; min-height: 96px; padding: 12px 52px 12px 14px; resize: vertical; background: var(--fondo-2);
    border: 1px solid var(--borde-2); border-radius: var(--radio-s); font-size: 14.5px; line-height: 1.5;
  }
  textarea:focus { border-color: rgba(34, 211, 238, 0.55); box-shadow: var(--anillo); }
  .micro { position: absolute; right: 8px; bottom: 10px; }
  .fila-botones { display: flex; gap: 6px; flex-wrap: wrap; }
  .historial { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
  .historial li { display: flex; align-items: center; gap: 10px; padding: 6px 4px 6px 8px; border-radius: 10px; }
  .historial li:hover { background: var(--superficie); }
  .origen { flex: none; display: grid; place-items: center; width: 26px; height: 26px; border-radius: 8px; background: var(--superficie-2); color: var(--texto-3); }
  .resumen { flex: 1; min-width: 0; display: flex; align-items: center; gap: 6px; font-size: 13.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .resumen :global(svg) { flex: none; }
  .solo-texto { display: block; }   /* con flex no salen los «…» */
  .cuando { flex: none; }
  .error { color: var(--error); font-size: 13.5px; }
</style>
