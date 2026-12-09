<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import {
    Folder, FolderPlus, Upload, Download, Eye, Trash, Pencil, MonitorUp, Smartphone, Inbox, Monitor, FileText, Image,
    Headphones, House, HardDrive, ChevronRight, ArrowLeft, Search, LayoutGrid, List, EllipsisVertical, FileArchive,
    FileSpreadsheet, Presentation, FileCode, File as IconoArchivo, AppWindow, Film, FileMusic, RefreshCw, X, Send, FolderOpen, ShieldOff,
    ArrowDownWideNarrow, Sparkles,
  } from '@lucide/svelte';
  import type { Component } from 'svelte';
  import { tienda, type Envio } from '../lib/tienda.svelte';
  import { rutas } from '../lib/rutas.svelte';
  import { get, post, ErrorApi } from '../lib/api';
  import { descargar, enlaceVer, subidas, tipoDe, seVe } from '../lib/archivos.svelte';
  import { bytes, haceCuanto } from '../lib/formato';
  import Boton from '../lib/ui/Boton.svelte';
  import Hoja from '../lib/ui/Hoja.svelte';
  import Campo from '../lib/ui/Campo.svelte';
  import Vacio from '../lib/ui/Vacio.svelte';
  import Segmentado from '../lib/ui/Segmentado.svelte';
  import Selector from '../lib/ui/Selector.svelte';
  import Miniatura from './archivos/Miniatura.svelte';
  import PanelSubidas from './archivos/PanelSubidas.svelte';

  interface Raiz { id: string; nombre: string; icono: string; ruta: string }
  interface Item { nombre: string; ruta: string; carpeta: boolean; tam: number; mod: number; ext: string; imagen: boolean }
  interface Listado { ruta: string; items: Item[]; truncado: boolean; migas: { nombre: string; ruta: string }[]; libre: number | null; padre: string | null }

  const ICONOS_RAIZ: Record<string, Component> = {
    inbox: Inbox, monitor: Monitor, 'file-text': FileText, download: Download, image: Image, music: Headphones,
    video: Film, house: House, 'hard-drive': HardDrive,
  };
  const ICONOS_TIPO: Record<string, Component> = {
    imagen: Image, video: Film, audio: FileMusic, comprimido: FileArchive, pdf: FileText, texto: FileText,
    tabla: FileSpreadsheet, presentacion: Presentation, programa: AppWindow, codigo: FileCode, otro: IconoArchivo,
  };

  // ------------------------------------------------------------------ estado ----
  let raices = $state<Raiz[]>([]);
  let recibidos = $state('');
  let sinPermiso = $state<string | null>(null);
  let listado = $state<Listado | null>(null);
  let cargando = $state(false);
  let error = $state<string | null>(null);
  let filtro = $state('');
  let buscar = $state(false);
  let orden = $state<'nombre' | 'fecha' | 'tam'>((localStorage.getItem('pilotopc.archivos.orden') as 'nombre') || 'nombre');
  let vista = $state<'lista' | 'cuadricula'>((localStorage.getItem('pilotopc.archivos.vista') as 'lista') || 'lista');
  let arrastrando = $state(false);
  let selector: HTMLInputElement | undefined = $state();

  const ruta = $derived(rutas.seccion === 'archivos' ? rutas.sub : '');
  const local = $derived(tienda.esLocal);
  const moviles = $derived(tienda.dispositivos.filter((d) => d.tipo === 'movil'));
  const destinos = $derived([{ valor: 'todos', etiqueta: 'Todos mis dispositivos' }, ...tienda.dispositivos.map((d) => ({ valor: d.id, etiqueta: d.nombre }))]);

  const items = $derived.by(() => {
    if (!listado) return [];
    const f = filtro.trim().toLowerCase();
    const l = f ? listado.items.filter((i) => i.nombre.toLowerCase().includes(f)) : [...listado.items];
    if (orden === 'fecha') l.sort((a, b) => Number(b.carpeta) - Number(a.carpeta) || b.mod - a.mod);
    else if (orden === 'tam') l.sort((a, b) => Number(b.carpeta) - Number(a.carpeta) || b.tam - a.tam);
    return l;
  });
  const fotos = $derived(items.filter((i) => i.imagen));

  $effect(() => localStorage.setItem('pilotopc.archivos.orden', orden));
  $effect(() => localStorage.setItem('pilotopc.archivos.vista', vista));

  // ------------------------------------------------------------------ cargar ----
  async function cargarRaices() {
    try {
      const r = await get<{ raices: Raiz[]; recibidos: string }>('/api/archivos/raices');
      raices = r.raices;
      recibidos = r.recibidos;
      sinPermiso = null;
    } catch (e) {
      const err = e as ErrorApi;
      if (err.estado === 403) sinPermiso = err.message;
      else error = err.message;
    }
  }

  async function cargar(r: string, silencioso = false) {
    if (!r) {
      listado = null;
      error = null;
      return;
    }
    if (!silencioso) cargando = true;
    try {
      const l = await get<Listado>(`/api/archivos?ruta=${encodeURIComponent(r)}`);
      if (r === ruta) {
        listado = l;
        error = null;
      }
    } catch (e) {
      const err = e as ErrorApi;
      if (err.estado === 403 && err.codigo === 'permiso') sinPermiso = err.message;
      else if (!silencioso) {
        error = err.message;
        listado = null;
      }
    } finally {
      cargando = false;
    }
  }

  onMount(() => {
    cargarRaices();
    if (tienda.esLocal && !tienda.dispositivos.length) tienda.cargarDispositivos().catch(() => {});
    if (!tienda.esLocal) tienda.cargarEnvios().catch(() => {});
  });

  $effect(() => {
    const r = ruta;
    untrack(() => {
      filtro = '';
      buscar = false;
      cargar(r);
    });
  });

  // el PC avisa cuando cambia algo (una subida terminada, otro dispositivo…)
  let ultimaVersion = tienda.versionArchivos;
  $effect(() => {
    const v = tienda.versionArchivos;
    if (v !== ultimaVersion) {
      ultimaVersion = v;
      untrack(() => { if (ruta) cargar(ruta, true); });
    }
  });

  function abrir(r: string) {
    rutas.ir('archivos/' + encodeURIComponent(r));
  }

  // ---------------------------------------------------------------- acciones ----
  let sel = $state<Item | null>(null);
  let hojaSel = $state(false);
  let hojaNombre = $state(false);
  let nombreNuevo = $state('');
  let modoNombre = $state<'carpeta' | 'renombrar'>('carpeta');
  let hojaBorrar = $state(false);
  let ocupado = $state(false);
  let hojaEnviar = $state(false);
  let paraEnviar = $state('todos');
  let pendientesEnviar = $state<File[]>([]);
  let verAbierto = $state(false);
  let ver = $state<{ item: Item; url: string; tipo: string } | null>(null);

  function elegir(i: Item) {
    if (i.carpeta) return abrir(i.ruta);
    sel = i;
    hojaSel = true;
  }
  function menu(i: Item, e: Event) {
    e.stopPropagation();
    sel = i;
    hojaSel = true;
  }

  async function bajar(i: Item) {
    hojaSel = false;
    try {
      await descargar({ ruta: i.ruta });
      tienda.avisar('ok', 'Descargando', i.nombre, 2500);
    } catch (e) {
      tienda.avisar('error', (e as Error).message);
    }
  }

  async function verArchivo(i: Item) {
    hojaSel = false;
    const t = tipoDe(i.ext);
    try {
      const url = await enlaceVer(i.ruta);
      if (t === 'imagen' || t === 'video' || t === 'audio') {
        ver = { item: i, url, tipo: t };
        verAbierto = true;
      } else {
        window.open(url, '_blank', 'noopener');
      }
    } catch (e) {
      tienda.avisar('error', (e as Error).message);
    }
  }

  let toqueVisor: { x: number; y: number } | null = null;

  async function pasarFoto(d: number) {
    if (!ver) return;
    const k = fotos.findIndex((f) => f.ruta === ver!.item.ruta);
    const sig = fotos[k + d];
    if (!sig) return;
    try {
      ver = { item: sig, url: await enlaceVer(sig.ruta), tipo: 'imagen' };
    } catch { /* nada */ }
  }

  async function abrirEnPC(i: Item) {
    hojaSel = false;
    await tienda.hacer('POST', '/api/archivos/abrir', { ruta: i.ruta }, local ? undefined : `Abierto en ${tienda.pc?.nombre ?? 'el PC'}`);
  }

  function pedirNombre(modo: 'carpeta' | 'renombrar') {
    modoNombre = modo;
    nombreNuevo = modo === 'renombrar' && sel ? sel.nombre : '';
    hojaSel = false;
    hojaNombre = true;
  }

  async function aceptarNombre() {
    const n = nombreNuevo.trim();
    if (!n) return;
    ocupado = true;
    const r = modoNombre === 'carpeta'
      ? await tienda.hacer('POST', '/api/archivos/carpeta', { dentro: listado?.ruta, nombre: n }, 'Carpeta creada')
      : await tienda.hacer('POST', '/api/archivos/renombrar', { ruta: sel?.ruta, nombre: n }, 'Nombre cambiado');
    ocupado = false;
    if (r) {
      hojaNombre = false;
      cargar(ruta, true);
    }
  }

  async function confirmarBorrar() {
    if (!sel) return;
    ocupado = true;
    const r = await tienda.hacer('POST', '/api/archivos/borrar', { ruta: sel.ruta }, 'Enviado a la papelera');
    ocupado = false;
    hojaBorrar = false;
    if (r) cargar(ruta, true);
  }

  async function enviarExistente(i: Item, para: string) {
    const r = await tienda.hacer('POST', '/api/archivos/enviar', { ruta: i.ruta, para });
    if (r) tienda.avisar('ok', 'Enviado', `«${i.nombre}» ya está en ${para === 'todos' ? 'tus dispositivos' : destinos.find((d) => d.valor === para)?.etiqueta}.`);
  }

  // ----------------------------------------------------------------- subir ----
  function subir(lista: FileList | File[] | null | undefined) {
    const files = [...(lista ?? [])].filter((f) => f.size > 0 || f.type);
    if (!files.length) return;
    if (local) {
      pendientesEnviar = files;
      if (tienda.dispositivos.length <= 1) enviarPendientes(tienda.dispositivos[0]?.id ?? 'todos');
      else hojaEnviar = true;
      return;
    }
    const carpeta = listado?.ruta ?? '';
    const nombre = listado?.migas.at(-1)?.nombre ?? 'Recibidos';
    subidas.subir(files, { carpeta, destino: nombre }, (s) => {
      if (s.estado === 'hecho' && ruta) cargar(ruta, true);
    });
  }

  function enviarPendientes(para: string) {
    hojaEnviar = false;
    const files = pendientesEnviar;
    pendientesEnviar = [];
    const destino = para === 'todos' ? 'tus dispositivos' : destinos.find((d) => d.valor === para)?.etiqueta ?? '';
    subidas.subir(files, { enviarA: para, destino: `enviado a ${destino}` });
  }

  function soltar(e: DragEvent) {
    e.preventDefault();
    arrastrando = false;
    subir(e.dataTransfer?.files);
  }

  // --------------------------------------------------------------- recibidos ----
  async function bajarEnvio(e: Envio) {
    try {
      await descargar({ envio: e.id });
    } catch (err) {
      tienda.avisar('error', (err as Error).message);
    }
  }
  async function quitarEnvio(e: Envio) {
    const r = await tienda.hacer('DELETE', `/api/archivos/envios/${e.id}`);
    if (r) tienda.envios = tienda.envios.filter((x) => x.id !== e.id);
  }

  const fechaCorta = (ts: number) => {
    const d = new Date(ts * 1000);
    const hoy = new Date();
    return d.toDateString() === hoy.toDateString()
      ? d.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })
      : d.toLocaleDateString('es-ES', { day: 'numeric', month: 'short', ...(d.getFullYear() !== hoy.getFullYear() ? { year: 'numeric' } : {}) });
  };
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="pagina" class:arrastrando
  ondragover={(e) => { if (e.dataTransfer?.types.includes('Files')) { e.preventDefault(); arrastrando = true; } }}
  ondragleave={(e) => { if (e.currentTarget === e.target || !(e.currentTarget as HTMLElement).contains(e.relatedTarget as Node)) arrastrando = false; }}
  ondrop={soltar}>
  <input bind:this={selector} type="file" multiple hidden onchange={(e) => { subir((e.currentTarget as HTMLInputElement).files); (e.currentTarget as HTMLInputElement).value = ''; }} />

  <header class="cabeza">
    <div>
      <h1>Archivos</h1>
      <p class="secundario">{local ? 'Envía archivos a tu móvil o mira lo que te ha llegado.' : `Las carpetas de ${tienda.pc?.nombre ?? 'tu PC'}, desde aquí.`}</p>
    </div>
    {#if !sinPermiso}
      <div class="fila">
        {#if listado && !local}
          <Boton variante="fantasma" icono={FolderPlus} onclick={() => pedirNombre('carpeta')}>Nueva carpeta</Boton>
        {/if}
        <Boton variante="primario" icono={local ? Send : Upload} onclick={() => selector?.click()}>
          {local ? 'Enviar al móvil' : listado ? 'Subir aquí' : 'Subir al PC'}
        </Boton>
      </div>
    {/if}
  </header>

  {#if sinPermiso}
    <Vacio icono={ShieldOff} titulo="El PC no comparte sus archivos" texto={local ? sinPermiso : 'Actívalo en el PC: Ajustes › Archivos y portapapeles.'} />
  {:else if !ruta}
    <!-- ======================== inicio: lo recibido + carpetas ======================== -->
    {#if !local && tienda.envios.length}
      <section class="bloque">
        <h2><Sparkles size={17} /> Te lo ha enviado el PC</h2>
        <ul class="envios">
          {#each tienda.envios as e (e.id)}
            <li>
              <span class="icono-tipo"><FileText size={18} /></span>
              <div class="texto">
                <strong title={e.nombre}>{e.nombre}</strong>
                <span class="terciario diminuto">{bytes(e.tam)} · {haceCuanto(e.ts)}</span>
              </div>
              <Boton tam="s" variante="primario" icono={Download} onclick={() => bajarEnvio(e)}>Descargar</Boton>
              <Boton tam="s" variante="fantasma" icono={X} titulo="Quitar de la lista" onclick={() => quitarEnvio(e)} />
            </li>
          {/each}
        </ul>
      </section>
    {/if}

    {#if local}
      <button class="zona" onclick={() => selector?.click()}>
        <span class="zona-icono"><Smartphone size={26} /></span>
        <strong>Suelta aquí archivos para enviarlos al móvil</strong>
        <span class="secundario pequeno">Le llegará un aviso para descargarlos (vale cualquier tamaño; se guardan 7 días).</span>
      </button>
      {#if tienda.envios.length}
        <section class="bloque">
          <h2>Enviados hace poco</h2>
          <ul class="envios">
            {#each tienda.envios as e (e.id)}
              <li>
                <span class="icono-tipo"><Send size={16} /></span>
                <div class="texto">
                  <strong title={e.nombre}>{e.nombre}</strong>
                  <span class="terciario diminuto">{bytes(e.tam)} · para {e.para === 'todos' ? 'todos' : tienda.dispositivos.find((d) => d.id === e.para)?.nombre ?? 'un dispositivo'} · {haceCuanto(e.ts)}</span>
                </div>
                <Boton tam="s" variante="fantasma" icono={X} titulo="Dejar de compartirlo" onclick={() => quitarEnvio(e)} />
              </li>
            {/each}
          </ul>
        </section>
      {/if}
    {/if}

    <section class="bloque">
      <h2>{local ? 'Carpetas de este PC' : 'Carpetas'}</h2>
      {#if raices.length}
        <div class="raices">
          {#each raices as r (r.id)}
            {@const I = ICONOS_RAIZ[r.icono] ?? Folder}
            <button class="raiz" class:destacada={r.id === 'recibidos'} onclick={() => abrir(r.ruta)}>
              <span class="raiz-icono"><I size={20} /></span>
              <span class="raiz-nombre">{r.nombre}</span>
              {#if r.id === 'recibidos'}<span class="terciario diminuto">{tienda.esLocal ? 'Lo que te mandan del móvil' : 'Lo que subes desde aquí'}</span>{/if}
            </button>
          {/each}
        </div>
      {:else if error}
        <p class="error">{error}</p>
      {:else}
        <div class="raices">{#each Array(6) as _, i (i)}<span class="raiz fantasma"></span>{/each}</div>
      {/if}
    </section>
  {:else}
    <!-- ================================ una carpeta ================================ -->
    <div class="barra">
      <button class="atras" onclick={() => (listado?.padre ? abrir(listado.padre) : rutas.ir('archivos'))} aria-label="Atrás"><ArrowLeft size={18} /></button>
      <nav class="migas" aria-label="Ruta">
        <a href="#/archivos">Carpetas</a>
        {#each listado?.migas ?? [] as m, i (m.ruta)}
          <ChevronRight size={14} />
          {#if i === (listado?.migas.length ?? 0) - 1}<span aria-current="page">{m.nombre}</span>
          {:else}<button onclick={() => abrir(m.ruta)}>{m.nombre}</button>{/if}
        {/each}
      </nav>
      <div class="herramientas">
        <Boton tam="s" variante="fantasma" icono={Search} titulo="Buscar en esta carpeta" onclick={() => (buscar = !buscar)} />
        <Boton tam="s" variante="fantasma" icono={ArrowDownWideNarrow} titulo="Ordenar: {orden === 'nombre' ? 'nombre' : orden === 'fecha' ? 'fecha' : 'tamaño'}"
          onclick={() => (orden = orden === 'nombre' ? 'fecha' : orden === 'fecha' ? 'tam' : 'nombre')} />
        <Boton tam="s" variante="fantasma" icono={vista === 'lista' ? LayoutGrid : List} titulo={vista === 'lista' ? 'Ver en cuadrícula' : 'Ver en lista'}
          onclick={() => (vista = vista === 'lista' ? 'cuadricula' : 'lista')} />
        <Boton tam="s" variante="fantasma" icono={RefreshCw} titulo="Actualizar" onclick={() => cargar(ruta)} />
      </div>
    </div>
    {#if buscar}
      <!-- svelte-ignore a11y_autofocus -->
      <Campo bind:valor={filtro} marcador="Buscar en esta carpeta…" aria-label="Buscar" autofocus />
    {/if}

    {#if error}
      <Vacio icono={FolderOpen} titulo="No se pudo abrir" texto={error}>
        <Boton onclick={() => rutas.ir('archivos')}>Volver a las carpetas</Boton>
      </Vacio>
    {:else if !listado}
      <ul class="lista">{#each Array(8) as _, i (i)}<li class="fila-archivo fantasma"></li>{/each}</ul>
    {:else if !items.length}
      <Vacio icono={filtro ? Search : FolderOpen} titulo={filtro ? `Nada coincide con «${filtro}»` : 'Carpeta vacía'}
        texto={filtro ? undefined : local ? undefined : 'Arrastra archivos aquí o pulsa «Subir aquí».'} />
    {:else}
      <ul class="lista" class:cuadricula={vista === 'cuadricula'} class:cargando>
        {#each items as i (i.ruta)}
          {@const I = i.carpeta ? Folder : ICONOS_TIPO[tipoDe(i.ext)] ?? IconoArchivo}
          <li>
            <button class="fila-archivo" class:carpeta={i.carpeta} onclick={() => elegir(i)}>
              {#if i.imagen}
                <Miniatura ruta={i.ruta} tam={vista === 'cuadricula' ? 132 : 40} radio={vista === 'cuadricula' ? 12 : 10} />
              {:else}
                <span class="icono-tipo {i.carpeta ? 'es-carpeta' : tipoDe(i.ext)}"><I size={vista === 'cuadricula' ? 34 : 19} /></span>
              {/if}
              <span class="texto">
                <span class="nombre" title={i.nombre}>{i.nombre}</span>
                <span class="meta terciario diminuto numeros">{i.carpeta ? 'Carpeta' : bytes(i.tam)} · {fechaCorta(i.mod)}</span>
              </span>
            </button>
            {#if !i.carpeta && !local}
              <button class="accion-rapida solo-escritorio" onclick={(e) => { e.stopPropagation(); bajar(i); }} aria-label="Descargar {i.nombre}" title="Descargar"><Download size={16} /></button>
            {/if}
            <button class="accion-rapida" onclick={(e) => menu(i, e)} aria-label="Más opciones de {i.nombre}" title="Más"><EllipsisVertical size={16} /></button>
          </li>
        {/each}
      </ul>
      <p class="pie terciario diminuto numeros">
        {items.length} {items.length === 1 ? 'elemento' : 'elementos'}{listado.truncado ? ' (solo los primeros: es una carpeta enorme)' : ''}{listado.libre !== null ? ` · ${bytes(listado.libre)} libres en el disco` : ''}
      </p>
    {/if}
  {/if}

  {#if arrastrando}
    <div class="soltar" aria-hidden="true">
      <div><Upload size={30} /><strong>{local ? 'Suelta para enviarlo al móvil' : `Suelta para subirlo a «${listado?.migas.at(-1)?.nombre ?? 'Recibidos'}»`}</strong></div>
    </div>
  {/if}
</div>

<PanelSubidas />

<!-- ============================== hojas ============================== -->
<Hoja bind:abierta={hojaSel} titulo={sel?.nombre} subtitulo={sel ? (sel.carpeta ? 'Carpeta' : `${bytes(sel.tam)} · ${fechaCorta(sel.mod)}`) : undefined} ancho={440}>
  {#if sel}
    {@const s = sel}
    <div class="menu">
      {#if s.carpeta}
        <button onclick={() => { hojaSel = false; abrir(s.ruta); }}><FolderOpen size={18} /> Abrir</button>
      {:else}
        {#if seVe(s.ext)}<button onclick={() => verArchivo(s)}><Eye size={18} /> Ver</button>{/if}
        {#if !local}<button onclick={() => bajar(s)}><Download size={18} /> Descargar en este dispositivo</button>{/if}
        {#if local}
          {#each moviles.length ? [...moviles.map((m) => ({ id: m.id, n: `Enviar a «${m.nombre}»` })), ...(moviles.length > 1 || tienda.dispositivos.length > moviles.length ? [{ id: 'todos', n: 'Enviar a todos mis dispositivos' }] : [])] : [{ id: 'todos', n: 'Enviar al móvil' }] as d (d.id)}
            <button onclick={() => { hojaSel = false; enviarExistente(s, d.id); }}><Smartphone size={18} /> {d.n}</button>
          {/each}
        {/if}
      {/if}
      <button onclick={() => abrirEnPC(s)}><MonitorUp size={18} /> {local ? 'Abrir' : 'Abrir en la pantalla del PC'}</button>
      <button onclick={() => pedirNombre('renombrar')}><Pencil size={18} /> Cambiar el nombre</button>
      <button class="peligro" onclick={() => { hojaSel = false; hojaBorrar = true; }}><Trash size={18} /> Mover a la papelera</button>
    </div>
  {/if}
</Hoja>

<Hoja bind:abierta={hojaNombre} titulo={modoNombre === 'carpeta' ? 'Nueva carpeta' : 'Cambiar el nombre'} ancho={420}>
  <form onsubmit={(e) => { e.preventDefault(); aceptarNombre(); }}>
    <!-- svelte-ignore a11y_autofocus -->
    <Campo bind:valor={nombreNuevo} marcador={modoNombre === 'carpeta' ? 'Nombre de la carpeta' : 'Nombre nuevo'} maxlength={200} autofocus />
  </form>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (hojaNombre = false)}>Cancelar</Boton>
    <Boton variante="primario" cargando={ocupado} deshabilitado={!nombreNuevo.trim()} onclick={aceptarNombre}>
      {modoNombre === 'carpeta' ? 'Crear' : 'Cambiar'}
    </Boton>
  {/snippet}
</Hoja>

<Hoja bind:abierta={hojaBorrar} titulo="¿Mover «{sel?.nombre}» a la papelera?" subtitulo="Podrás recuperarlo desde la papelera del PC." ancho={420}>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (hojaBorrar = false)}>Cancelar</Boton>
    <Boton variante="peligro" icono={Trash} cargando={ocupado} onclick={confirmarBorrar}>A la papelera</Boton>
  {/snippet}
</Hoja>

<Hoja bind:abierta={hojaEnviar} titulo="¿A quién se lo envío?" subtitulo="{pendientesEnviar.length} {pendientesEnviar.length === 1 ? 'archivo' : 'archivos'}" ancho={420}>
  <Selector bind:valor={paraEnviar} opciones={destinos} />
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => { hojaEnviar = false; pendientesEnviar = []; }}>Cancelar</Boton>
    <Boton variante="primario" icono={Send} onclick={() => enviarPendientes(paraEnviar)}>Enviar</Boton>
  {/snippet}
</Hoja>

{#snippet pieVisor()}
  {#if ver}
    {@const v = ver}
    <Boton icono={Download} onclick={() => bajar(v.item)}>Descargar</Boton>
  {/if}
{/snippet}

<svelte:window onkeydown={(e) => {
  if (!verAbierto || ver?.tipo !== 'imagen' || e.altKey || e.ctrlKey || e.metaKey) return;
  if (e.key === 'ArrowLeft') { e.preventDefault(); pasarFoto(-1); }
  else if (e.key === 'ArrowRight') { e.preventDefault(); pasarFoto(1); }
}} />

<Hoja bind:abierta={verAbierto} titulo={ver?.item.nombre} subtitulo={ver ? bytes(ver.item.tam) : undefined} ancho={980} alCerrar={() => (ver = null)}
  pie={local ? undefined : pieVisor}>
  {#if ver}
    <div class="visor" role="group" aria-label="Visor" ontouchstart={(e) => { const t = e.touches[0]; toqueVisor = e.touches.length === 1 ? { x: t.clientX, y: t.clientY } : null; }}
      ontouchend={(e) => {
        const t = e.changedTouches[0];
        if (!toqueVisor || ver?.tipo !== 'imagen') return;
        const dx = t.clientX - toqueVisor.x, dy = t.clientY - toqueVisor.y;
        toqueVisor = null;
        if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) pasarFoto(dx < 0 ? 1 : -1);
      }}>
      {#if ver.tipo === 'imagen'}
        {#key ver.url}<img src={ver.url} alt={ver.item.nombre} />{/key}
        {#if fotos.length > 1}
          <button class="pasar izq" onclick={() => pasarFoto(-1)} aria-label="Anterior" disabled={fotos[0]?.ruta === ver.item.ruta}><ArrowLeft size={20} /></button>
          <button class="pasar der" onclick={() => pasarFoto(1)} aria-label="Siguiente" disabled={fotos.at(-1)?.ruta === ver.item.ruta}><ChevronRight size={22} /></button>
        {/if}
      {:else if ver.tipo === 'video'}
        <!-- svelte-ignore a11y_media_has_caption -->
        <video src={ver.url} controls autoplay playsinline></video>
      {:else}
        <audio src={ver.url} controls autoplay></audio>
      {/if}
    </div>
  {/if}
</Hoja>

<style>
  .pagina { position: relative; display: flex; flex-direction: column; gap: 20px; max-width: 1100px; margin: 0 auto; min-height: 60vh; }
  .cabeza { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
  .cabeza p { margin-top: 6px; }
  .bloque { display: flex; flex-direction: column; gap: 12px; }
  .bloque h2 { display: flex; align-items: center; gap: 8px; font-size: 15px; color: var(--texto-2); font-weight: 600; }
  .bloque h2 :global(svg) { color: var(--acento); }

  .envios { list-style: none; margin: 0; padding: 6px; display: flex; flex-direction: column; gap: 2px; border-radius: var(--radio-l);
    background: var(--superficie); border: 1px solid var(--borde); }
  .envios li { display: flex; align-items: center; gap: 12px; padding: 8px; border-radius: 12px; }
  .envios .texto { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .envios strong { font-size: 14px; font-weight: 560; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

  .zona {
    display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 34px 20px; border-radius: var(--radio-l);
    border: 1.5px dashed rgba(34, 211, 238, 0.35); background: radial-gradient(80% 120% at 50% 0%, rgba(34, 211, 238, 0.08), transparent 70%), var(--superficie);
    color: var(--texto); text-align: center; transition: border-color var(--rapido), background var(--rapido);
  }
  .zona:hover { border-color: rgba(34, 211, 238, 0.7); }
  .zona strong { font-size: 16px; font-weight: 600; }
  .zona-icono { display: grid; place-items: center; width: 54px; height: 54px; border-radius: 17px; background: var(--acento-suave); color: var(--acento); margin-bottom: 4px; }

  .raices { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 10px; }
  .raiz {
    display: flex; flex-direction: column; align-items: flex-start; gap: 4px; padding: 16px; min-height: 96px; border-radius: 18px;
    border: 1px solid var(--borde); background: var(--superficie); color: var(--texto); text-align: left;
    transition: border-color var(--rapido), transform var(--rapido), background var(--rapido);
  }
  .raiz:hover { border-color: var(--borde-2); background: var(--superficie-2); }
  .raiz:active { transform: scale(0.98); }
  .raiz-icono { display: grid; place-items: center; width: 38px; height: 38px; margin-bottom: 6px; border-radius: 12px; background: var(--superficie-3); color: var(--acento); }
  .raiz.destacada .raiz-icono { background: var(--degradado); color: #061018; }
  .raiz-nombre { font-weight: 580; font-size: 14.5px; }
  .raiz.fantasma, .fila-archivo.fantasma { height: 96px; animation: latido 1.4s ease-in-out infinite; }

  .barra { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .atras { flex: none; display: grid; place-items: center; width: 36px; height: 36px; border: 0; border-radius: 11px; background: var(--superficie-2); color: var(--texto); }
  .migas { flex: 1; min-width: 0; display: flex; align-items: center; gap: 4px; overflow-x: auto; white-space: nowrap; scrollbar-width: none; font-size: 14px; }
  .migas :global(svg) { flex: none; color: var(--texto-3); }
  .migas a, .migas button { padding: 4px 6px; border: 0; border-radius: 7px; background: none; color: var(--texto-2); font-size: 14px; }
  .migas a:hover, .migas button:hover { background: var(--superficie-2); color: var(--texto); text-decoration: none; }
  .migas span { padding: 4px 6px; font-weight: 600; }
  .herramientas { flex: none; display: flex; gap: 2px; }

  .lista { list-style: none; margin: 0; padding: 6px; display: flex; flex-direction: column; gap: 1px; border-radius: var(--radio-l);
    background: var(--superficie); border: 1px solid var(--borde); transition: opacity var(--rapido); }
  .lista.cargando { opacity: 0.6; }
  .lista li { position: relative; display: flex; align-items: center; border-radius: 12px; }
  .lista li:hover { background: var(--superficie-2); }
  .fila-archivo {
    flex: 1; min-width: 0; display: flex; align-items: center; gap: 12px; padding: 8px 8px; border: 0; background: none;
    color: var(--texto); text-align: left; border-radius: 12px;
  }
  .lista .fila-archivo.fantasma { height: 56px; }
  .texto { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; }
  .nombre { font-size: 14.5px; font-weight: 520; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .carpeta .nombre { font-weight: 580; }
  .icono-tipo { flex: none; display: grid; place-items: center; width: 40px; height: 40px; border-radius: 10px; background: var(--superficie-2); color: var(--texto-2); }
  .icono-tipo.es-carpeta { background: rgba(34, 211, 238, 0.12); color: var(--acento); }
  .icono-tipo.imagen, .icono-tipo.video { color: #a78bfa; }
  .icono-tipo.audio { color: #f472b6; }
  .icono-tipo.pdf { color: #f87171; }
  .icono-tipo.tabla { color: #34d399; }
  .icono-tipo.presentacion { color: #fb923c; }
  .icono-tipo.comprimido { color: #fbbf24; }
  .icono-tipo.programa, .icono-tipo.codigo { color: #60a5fa; }
  .accion-rapida { flex: none; display: grid; place-items: center; width: 34px; height: 34px; margin-right: 4px; border: 0; border-radius: 9px; background: none; color: var(--texto-3); }
  .accion-rapida:hover { background: var(--superficie-3); color: var(--texto); }

  .lista.cuadricula { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; padding: 10px; }
  .cuadricula li { flex-direction: column; align-items: stretch; }
  .cuadricula .fila-archivo { flex-direction: column; align-items: stretch; gap: 8px; padding: 9px; }
  .cuadricula .icono-tipo, .cuadricula :global(.mini) { width: 100% !important; height: auto !important; aspect-ratio: 1; border-radius: 12px; }
  .cuadricula .accion-rapida { position: absolute; top: 12px; right: 8px; background: rgba(11, 13, 18, 0.65); color: var(--texto); backdrop-filter: blur(6px); }
  .cuadricula .accion-rapida.solo-escritorio { display: none; }
  .pie { text-align: center; }

  .soltar {
    position: absolute; inset: -12px; z-index: 30; display: grid; place-items: center; border-radius: 24px;
    background: rgba(11, 13, 18, 0.78); border: 2px dashed var(--acento); backdrop-filter: blur(4px); pointer-events: none;
    animation: aparecer var(--rapido) both;
  }
  .soltar div { display: flex; flex-direction: column; align-items: center; gap: 12px; color: var(--acento); }
  .soltar strong { color: var(--texto); font-size: 17px; }

  .menu { display: flex; flex-direction: column; gap: 2px; margin: -6px -8px; }
  .menu button {
    display: flex; align-items: center; gap: 14px; padding: 12px; border: 0; border-radius: 12px; background: none; color: var(--texto);
    font-size: 15px; font-weight: 520; text-align: left;
  }
  .menu button :global(svg) { color: var(--texto-2); }
  .menu button:hover { background: var(--superficie); }
  .menu button.peligro, .menu button.peligro :global(svg) { color: var(--error); }

  .visor { position: relative; display: grid; place-items: center; min-height: 200px; margin: -6px -8px; }
  .visor img, .visor video { max-width: 100%; max-height: 72vh; border-radius: 12px; display: block; }
  .visor audio { width: 100%; }
  .pasar {
    position: absolute; top: 50%; translate: 0 -50%; display: grid; place-items: center; width: 42px; height: 42px; border: 0;
    border-radius: 50%; background: rgba(11, 13, 18, 0.7); color: #fff; backdrop-filter: blur(8px);
  }
  .pasar:disabled { opacity: 0; pointer-events: none; }
  .pasar.izq { left: 8px; }
  .pasar.der { right: 8px; }
  .error { color: var(--error); }
  @media (max-width: 760px) {
    .raices { grid-template-columns: 1fr 1fr; }
    .lista.cuadricula { grid-template-columns: repeat(auto-fill, minmax(110px, 1fr)); }
  }
</style>
