<script lang="ts">
  import { onMount } from 'svelte';
  import {
    ChevronLeft, Keyboard, Volume2, VolumeX, Maximize, Minimize, SlidersHorizontal, Hand, MousePointer2, ZoomOut,
    RefreshCw, House, Camera, CircleHelp, Square, LoaderCircle, Send, Eye, Unplug, ShieldOff, Users, ChevronDown,
    Sparkles, Smartphone, Zap, Circle, ClipboardList, MonitorOff,
  } from '@lucide/svelte';
  import { tienda } from '../lib/tienda.svelte';
  import { post } from '../lib/api';
  import { Visor, codecsDisponibles, type EstadoVisor, type Cierre, type Hola, type InfoVideo, type Stats, type Calidad } from '../lib/pantalla/visor';
  import { Altavoz, type EstadoAltavoz } from '../lib/pantalla/altavoz';
  import { Gestos, type Vista, type Rect, type ModoTactil, type Marca } from '../lib/pantalla/gestos';
  import { TecladoMovil } from '../lib/pantalla/tecladoMovil';
  import { traducir, esModificador, type Mod, type TeclaBarra } from '../lib/pantalla/teclas';
  import BarraTeclas from './pantalla/BarraTeclas.svelte';
  import Cursor from './pantalla/Cursor.svelte';
  import Hoja from '../lib/ui/Hoja.svelte';
  import Segmentado from '../lib/ui/Segmentado.svelte';
  import Interruptor from '../lib/ui/Interruptor.svelte';
  import Boton from '../lib/ui/Boton.svelte';
  import Punto from '../lib/ui/Punto.svelte';
  import Logo from '../lib/Logo.svelte';
  import BotonMicro from '../lib/ui/BotonMicro.svelte';
  import BotonesRapidos from './botones/BotonesRapidos.svelte';
  import { juntar } from '../lib/voz.svelte';
  import { rutas } from '../lib/rutas.svelte';
  import { alPulsarAtras, llamarNativo, nativo } from '../lib/android';

  // ------------------------------------------------------------ preferencias ----
  interface Prefs { calidad: Calidad; fps: number; modo: ModoTactil; stats: boolean; ayudaVista: boolean }
  const CLAVE = 'pilotopc.pantalla';
  function leerPrefs(): Prefs {
    const d: Prefs = { calidad: 'auto', fps: 30, modo: 'tocar', stats: false, ayudaVista: false };
    try {
      return { ...d, ...JSON.parse(localStorage.getItem(CLAVE) || '{}') };
    } catch {
      return d;
    }
  }
  let prefs = $state<Prefs>(leerPrefs());
  $effect(() => {
    const p = JSON.stringify(prefs);
    try {
      localStorage.setItem(CLAVE, p);
    } catch {
      /* nada */
    }
  });

  // ------------------------------------------------------------------ estado ----
  let raiz: HTMLDivElement | undefined = $state();
  let area: HTMLDivElement | undefined = $state();
  let canvas: HTMLCanvasElement | undefined = $state();
  let campo: HTMLTextAreaElement | undefined = $state();

  let estado = $state<EstadoVisor>('conectando');
  let cierre = $state<Cierre | null>(null);
  let hola = $state<Hola | null>(null);
  let video = $state<InfoVideo | null>(null);
  let stats = $state<Stats | null>(null);
  let hayImagen = $state(false);
  let cursorPC = $state({ x: 0.5, y: 0.5, v: false, f: 'flecha' });
  let cursorLocal = $state<{ x: number; y: number } | null>(null);
  let localHasta = 0;
  let vista = $state<Vista>({ escala: 1, tx: 0, ty: 0 });
  let base = $state<Rect>({ x: 0, y: 0, w: 0, h: 0 });
  let tamArea = $state({ w: 0, h: 0 });
  let anclaY = 0.5;

  let teclas = $state(false);
  let tecladoMovil = $state(false);
  let enfocada = $state(false);
  let sonido = $state<EstadoAltavoz>('apagado');
  let opciones = $state(false);
  let ayuda = $state(false);
  let escribir = $state(false);
  let textoEscribir = $state('');
  let conIntro = $state(false);
  let pegados = $state<Partial<Record<Mod, 'una' | 'fija'>>>({});
  let marcas = $state<{ id: number; tipo: Marca; x: number; y: number }[]>([]);
  let completa = $state(false);
  let barraVisible = $state(true);
  let ratonEncima = $state(false);
  let horizontalBajo = $state(false);
  let soloVerCerrado = $state(false);
  let herramientas = $state(false);
  let grabando = $state(false);
  let grabandoDesde = $state(0);
  let parcialEscribir = $state('');
  let grabarAlEntrar = rutas.sub === 'grabar';

  const tactil = matchMedia('(pointer: coarse)').matches;
  const superpuesta = $derived(completa || horizontalBajo);

  let visor: Visor | null = null;
  let altavoz: Altavoz | null = null;
  let gestos: Gestos | null = null;
  let idMarca = 0;
  let ocultarTimer: ReturnType<typeof setTimeout> | null = null;
  let winSolo = false;

  // ---------------------------------------------------------------- derivados ----
  const nombrePC = $derived(tienda.pc?.nombre ?? 'tu PC');
  const control = $derived(hola?.control ?? true);
  const cur = $derived(cursorLocal ?? cursorPC);
  const curPx = $derived({
    x: base.x + vista.tx + cur.x * base.w * vista.escala,
    y: base.y + vista.ty + cur.y * base.h * vista.escala,
  });
  const tamCursor = $derived(video ? Math.min(1.2, Math.max(0.75, ((base.w * vista.escala) / video.mon_ancho) * 1.3)) : 1);
  const verCursor = $derived(hayImagen && cursorPC.v && !ratonEncima);
  const CSS_CURSOR: Record<string, string> = {
    flecha: 'default', texto: 'text', espera: 'wait', progreso: 'progress', cruz: 'crosshair', mano: 'pointer',
    mover: 'move', prohibido: 'not-allowed', redim_nwse: 'nwse-resize', redim_nesw: 'nesw-resize',
    redim_we: 'ew-resize', redim_ns: 'ns-resize',
  };
  const cursorCss = $derived(control ? CSS_CURSOR[cursorPC.f] ?? 'default' : 'default');
  const calidadRed = $derived(!stats ? 'apagado' : stats.rtt < 90 && stats.atasco < 0.2 ? 'ok' : stats.rtt < 250 ? 'aviso' : 'error');
  const subtitulo = $derived(
    estado === 'cerrado' ? 'Desconectado'
      : !hayImagen ? 'Conectando…'
      : estado === 'reconectando' ? 'Reconectando…'
      : `${video?.tipo === 'jpeg' ? 'Imágenes' : video?.tipo === 'vp8' ? 'VP8' : 'H.264'}${stats ? ` · ${stats.pintados} fps · ${stats.rtt} ms` : ''}${control ? '' : ' · solo ver'}`,
  );

  const OPC_CALIDAD = [
    { valor: 'auto', etiqueta: 'Auto' }, { valor: 'alta', etiqueta: 'Alta' }, { valor: 'media', etiqueta: 'Media' },
    { valor: 'baja', etiqueta: 'Baja' }, { valor: 'minima', etiqueta: 'Mínima' },
  ] as { valor: Calidad; etiqueta: string }[];
  const OPC_FPS = [{ valor: '15', etiqueta: '15 fps' }, { valor: '30', etiqueta: '30 fps' }, { valor: '60', etiqueta: '60 fps' }];
  const OPC_MODO = [{ valor: 'tocar', etiqueta: 'Tocar', icono: Hand }, { valor: 'raton', etiqueta: 'Ratón', icono: MousePointer2 }] as
    { valor: ModoTactil; etiqueta: string; icono: typeof Hand }[];
  const opcMonitores = $derived((hola?.monitores ?? []).map((m) => ({
    valor: String(m.n), etiqueta: `${m.n}${m.principal ? ' · principal' : ''}`,
  })));

  // --------------------------------------------------------------- geometría ----
  function ajustar() {
    if (!area) return;
    const w = area.clientWidth;
    const h = area.clientHeight;
    const vw = video?.mon_ancho ?? 16;
    const vh = video?.mon_alto ?? 9;
    const s = Math.min(w / vw, h / vh);
    tamArea = { w, h };
    // móvil en vertical: la imagen arriba (como un vídeo), con sitio debajo para la pista de girar
    anclaY = tactil && h > w * 1.25 ? 0.3 : 0.5;
    base = { x: (w - vw * s) / 2, y: (h - vh * s) * anclaY, w: vw * s, h: vh * s };
    ponerVista(vista);
  }

  function ponerVista(v: Vista) {
    const b = base;
    const { w, h } = tamArea;
    const s = Math.min(6, Math.max(1, v.escala));
    const W = b.w * s;
    const H = b.h * s;
    const tx = W <= w + 0.5 ? (w - W) / 2 - b.x : Math.min(-b.x, Math.max(w - W - b.x, v.tx));
    const ty = H <= h + 0.5 ? (h - H) * anclaY - b.y : Math.min(-b.y, Math.max(h - H - b.y, v.ty));
    vista = { escala: s, tx, ty };
  }

  // ------------------------------------------------------------ modificadores ----
  function alMod(m: Mod) {
    const e = pegados[m];
    pegados = { ...pegados, [m]: e === undefined ? 'una' : e === 'una' ? 'fija' : undefined };
  }

  function consumirPegados(): Mod[] {
    const mods = (Object.keys(pegados) as Mod[]).filter((m) => pegados[m]);
    if (mods.some((m) => pegados[m] === 'una')) {
      const n = { ...pegados };
      for (const m of mods) if (n[m] === 'una') n[m] = undefined;
      pegados = n;
    }
    return mods;
  }

  function alTecla(t: TeclaBarra) {
    if (!t.tecla || !visor) return;
    const mods = [...(t.mods ?? [])];
    for (const m of consumirPegados()) if (!mods.includes(m)) mods.push(m);
    visor.entrada({ t: 'tecla', tecla: t.tecla, mods });
    navigator.vibrate?.(5);
  }

  // ----------------------------------------------------------------- teclado ----
  function alPulsar(e: KeyboardEvent) {
    if (e.target !== area || !visor) return;
    if (e.key === 'Meta' || e.key === 'OS') {
      winSolo = true;
      e.preventDefault();
      return;
    }
    if (esModificador(e)) return;
    winSolo = false;
    const o = traducir(e);
    if (!o) return;
    e.preventDefault();
    const extra = consumirPegados();
    if (o.t === 'texto' && extra.length) visor.entrada({ t: 'tecla', tecla: o.texto.toLowerCase(), mods: extra });
    else if (o.t === 'tecla') visor.entrada({ ...o, mods: [...o.mods, ...extra.filter((m) => !o.mods.includes(m))] });
    else visor.entrada(o);
  }

  function alSoltar(e: KeyboardEvent) {
    if ((e.key === 'Meta' || e.key === 'OS') && winSolo) visor?.entrada({ t: 'tecla', tecla: 'win', mods: [] });
    winSolo = false;
  }

  function alternarTeclado() {
    if (!tactil) {
      teclas = !teclas;
      area?.focus({ preventScroll: true });
      return;
    }
    if (teclas) {
      campo?.blur();
      teclas = false;
      return;
    }
    teclas = true;
    campo?.focus({ preventScroll: true });
  }

  function alternarTecladoMovil() {
    if (!campo) return;
    if (document.activeElement === campo) campo.blur();
    else {
      teclas = true;
      campo.focus({ preventScroll: true });
    }
  }

  function enviarTexto() {
    if (!visor || !textoEscribir) return;
    const t = textoEscribir.replace(/\r\n?/g, '\n');
    for (let i = 0; i < t.length; i += 1500) visor.entrada({ t: 'texto', texto: t.slice(i, i + 1500) });
    if (conIntro) visor.entrada({ t: 'tecla', tecla: 'enter', mods: [] });
    tienda.avisar('ok', 'Escrito en el PC', undefined, 2500);
    textoEscribir = '';
    escribir = false;
  }

  // ------------------------------------------------------------ marcas y barra ----
  function ponerMarca(tipo: Marca, x: number, y: number) {
    const id = ++idMarca;
    marcas = [...marcas.slice(-5), { id, tipo, x, y }];
    setTimeout(() => (marcas = marcas.filter((m) => m.id !== id)), tipo === 'mantener' ? 700 : 520);
  }

  function mostrarBarra() {
    barraVisible = true;
    programarOcultar();
  }
  function programarOcultar() {
    if (ocultarTimer) clearTimeout(ocultarTimer);
    if (superpuesta && !opciones) ocultarTimer = setTimeout(() => (barraVisible = false), 3200);
  }

  async function alternarCompleta() {
    if (nativo()?.pantallaCompleta) {
      // En la app la WebView ya ocupa toda la pantalla: Android esconde sus barras y gira si hace falta.
      ponerCompletaApp(!completa);
      return;
    }
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
        return;
      }
      await raiz?.requestFullscreen({ navigationUI: 'hide' });
      const o = screen.orientation as ScreenOrientation & { lock?: (o: string) => Promise<void> };
      if (tactil && video && video.mon_ancho > video.mon_alto) await o.lock?.('landscape').catch(() => {});
      const kb = (navigator as Navigator & { keyboard?: { lock?: () => Promise<void> } }).keyboard;
      if (!tactil) await kb?.lock?.().catch(() => {});
    } catch {
      tienda.avisar('info', 'Este navegador no deja usar la pantalla completa');
    }
  }

  function ponerCompletaApp(si: boolean) {
    completa = si;
    llamarNativo('pantallaCompleta', si, !!(si && tactil && video && video.mon_ancho > video.mon_alto));
    if (si) mostrarBarra();
    else barraVisible = true;
  }

  function alCambiarCompleta() {
    completa = !!document.fullscreenElement;
    if (!completa) {
      try {
        screen.orientation?.unlock?.();
      } catch {
        /* nada */
      }
      (navigator as Navigator & { keyboard?: { unlock?: () => void } }).keyboard?.unlock?.();
      barraVisible = true;
    } else {
      mostrarBarra();
    }
  }

  // -------------------------------------------------------------- acciones ----
  async function alternarSonido() {
    if (!altavoz) return;
    if (sonido === 'apagado' || sonido === 'error') await altavoz.encender();
    else altavoz.apagar();
  }

  function cambiarCalidad(c: Calidad) {
    prefs.calidad = c;
    visor?.configurar({ calidad: c });
  }
  function cambiarFps(f: string) {
    prefs.fps = Number(f);
    visor?.configurar({ fps: prefs.fps });
  }
  function cambiarMonitor(m: string) {
    visor?.configurar({ monitor: Number(m) });
    ponerVista({ escala: 1, tx: 0, ty: 0 });
  }
  function cambiarModo(m: ModoTactil) {
    prefs.modo = m;
    cursorLocal = null;
    tienda.avisar('info', m === 'raton' ? 'Modo ratón' : 'Modo tocar',
      m === 'raton' ? 'Mueve el dedo para llevar el puntero y toca para hacer clic.' : 'Toca donde quieras hacer clic.', 2600);
  }

  function reconectar() {
    cierre = null;
    hayImagen = false;
    visor?.conectar();
  }

  async function guardarCaptura() {
    const b = await visor?.captura();
    if (!b) return;
    const a = document.createElement('a');
    const f = new Date();
    const dd = (n: number) => String(n).padStart(2, '0');
    a.href = URL.createObjectURL(b);
    a.download = `Pantalla ${f.getFullYear()}-${dd(f.getMonth() + 1)}-${dd(f.getDate())} ${dd(f.getHours())}.${dd(f.getMinutes())}.${dd(f.getSeconds())}.png`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }

  // ------------------------------------------------------------- grabar macro ----
  function alternarGrabar() {
    if (!visor) return;
    if (grabando) {
      visor.enviar({ t: 'grabar', si: false });
      return;
    }
    if (tienda.macroSonando) return tienda.avisar('aviso', 'Hay una macro sonando', 'Detenla antes de grabar otra.');
    visor.enviar({ t: 'grabar', si: true });
    herramientas = false;
  }

  function cerrarAyuda() {
    ayuda = false;
    prefs.ayudaVista = true;
  }

  // ---------------------------------------------------------------- arranque ----
  onMount(() => {
    if (!canvas || !area || !campo) return;
    const v = new Visor(canvas, {
      estado: (e, c) => {
        estado = e;
        cierre = c ?? null;
        if (e === 'viendo') hayImagen = true;           // también al volver a conectar
        if (e === 'cerrado' && c?.codigo === 4401) tienda.comprobarSesion();
      },
      hola: (h) => (hola = h),
      video: (i) => {
        video = i;
        ajustar();
      },
      cursor: (c) => {
        cursorPC = c;
        if (cursorLocal && performance.now() > localHasta) cursorLocal = null;
      },
      stats: (s) => (stats = s),
      aviso: (t) => tienda.avisar('aviso', 'Pantalla remota', t, 6000),
      grabacion: (g) => {
        if (g.estado === 'grabando') {
          grabando = true;
          grabandoDesde = Date.now();
        } else {
          grabando = false;
          if (g.estado === 'lista') tienda.grabacion = { ...g, donde: 'remoto' };
          else tienda.avisar('error', 'No se pudo grabar', g.error);
        }
      },
      primeraImagen: () => {
        if (grabarAlEntrar && control) {
          grabarAlEntrar = false;
          setTimeout(() => alternarGrabar(), 400);
        }
        hayImagen = true;
        if (tactil && !prefs.ayudaVista) ayuda = true;
        if (!tactil) area?.focus({ preventScroll: true });
      },
    });
    visor = v;
    v.calidad = prefs.calidad;
    v.fps = prefs.fps;
    codecsDisponibles().then((c) => {
      v.codecs = c;
      v.conectar();
    });

    const a = area;
    gestos = new Gestos({
      area: a,
      modo: () => (tactil ? prefs.modo : 'tocar'),
      base: () => base,
      vista: () => vista,
      ponerVista,
      monitor: () => ({ ancho: video?.mon_ancho ?? 1920, alto: video?.mon_alto ?? 1080 }),
      cursor: () => cursorLocal ?? { x: cursorPC.x, y: cursorPC.y },
      moverCursorLocal: (x, y) => {
        cursorLocal = { x, y };
        localHasta = performance.now() + 450;
      },
      mover: (x, y) => v.mover(x, y),
      entrada: (o) => v.entrada(o),
      modsPegados: consumirPegados,
      marca: ponerMarca,
      vibrar: (ms) => {
        try {
          navigator.vibrate?.(ms);
        } catch {
          /* nada */
        }
      },
      tresDedos: alternarTecladoMovil,
      alTocar: () => {
        if (superpuesta) barraVisible = false;
      },
    });

    const tm = new TecladoMovil(campo, {
      texto: (t) => v.entrada({ t: 'texto', texto: t }),
      borrar: (n) => {
        for (let i = 0; i < n; i++) v.entrada({ t: 'tecla', tecla: 'backspace', mods: [] });
      },
      tecla: (tecla, mods) => v.entrada({ t: 'tecla', tecla, mods }),
      modsPegados: consumirPegados,
    });

    altavoz = new Altavoz((e, t) => {
      sonido = e;
      if (e === 'error' && t) tienda.avisar('aviso', 'Sonido del PC', t, 6000);
    });

    const ro = new ResizeObserver(() => ajustar());
    ro.observe(a);
    const mq = matchMedia('(max-height: 520px) and (orientation: landscape)');
    const alGirar = () => {
      horizontalBajo = mq.matches;
      if (horizontalBajo) programarOcultar();
      else barraVisible = true;
    };
    alGirar();
    mq.addEventListener('change', alGirar);
    document.addEventListener('fullscreenchange', alCambiarCompleta);
    llamarNativo('mantenerEncendida', true);
    const quitarAtras = alPulsarAtras(() => {
      if (teclas) {
        alternarTeclado();
        return true;
      }
      if (completa && nativo()?.pantallaCompleta) {
        ponerCompletaApp(false);
        return true;
      }
      return false;
    });

    return () => {
      quitarAtras();
      llamarNativo('mantenerEncendida', false);
      if (completa && nativo()?.pantallaCompleta) llamarNativo('pantallaCompleta', false, false);
      v.cerrar();
      gestos?.destruir();
      tm.destruir();
      altavoz?.destruir();
      ro.disconnect();
      mq.removeEventListener('change', alGirar);
      document.removeEventListener('fullscreenchange', alCambiarCompleta);
      if (ocultarTimer) clearTimeout(ocultarTimer);
      if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    };
  });
</script>

<div class="pantalla" class:superpuesta bind:this={raiz}>
  <header class="barra" class:escondida={superpuesta && !barraVisible}>
    <a class="boton-barra volver" href="#/inicio" aria-label="Volver al inicio"><ChevronLeft size={22} /></a>
    <div class="titulo">
      <span class="nombre"><Punto estado={estado === 'cerrado' ? 'error' : hayImagen ? calidadRed : 'aviso'} latido={!hayImagen || estado === 'reconectando'} />{nombrePC}</span>
      <span class="sub">{subtitulo}</span>
    </div>
    {#if tienda.ocupado}
      <button class="chip-ia" onclick={() => post('/api/detener')} title="La IA está usando el PC. Toca para detenerla.">
        <span class="anillo-ia"></span><span class="txt">IA trabajando</span><Square size={11} fill="currentColor" />
      </button>
    {/if}
    <div class="acciones">
      {#if tactil && control}
        <button class="boton-barra" onclick={() => cambiarModo(prefs.modo === 'tocar' ? 'raton' : 'tocar')}
          aria-label={prefs.modo === 'tocar' ? 'Modo tocar (cambiar a ratón)' : 'Modo ratón (cambiar a tocar)'} title="Tocar / Ratón">
          {#if prefs.modo === 'tocar'}<Hand size={19} />{:else}<MousePointer2 size={19} />{/if}
        </button>
      {/if}
      {#if control}
        <button class="boton-barra" class:activo={teclas} onclick={alternarTeclado} aria-label="Teclado" aria-pressed={teclas} title="Teclado">
          <Keyboard size={19} />
        </button>
      {/if}
      <button class="boton-barra" class:activo={sonido === 'sonando'} onclick={alternarSonido}
        aria-label={sonido === 'apagado' || sonido === 'error' ? 'Oír el sonido del PC' : 'Silenciar'} aria-pressed={sonido === 'sonando'} title="Sonido del PC">
        {#if sonido === 'conectando'}<LoaderCircle size={19} class="gira" />{:else if sonido === 'sonando'}<Volume2 size={19} />{:else}<VolumeX size={19} />{/if}
      </button>
      <button class="boton-barra" class:activo={herramientas} onclick={() => (herramientas = true)} aria-label="Botones rápidos y herramientas" title="Botones rápidos">
        <Zap size={18} />
      </button>
      <button class="boton-barra" onclick={alternarCompleta} aria-label={completa ? 'Salir de pantalla completa' : 'Pantalla completa'} title="Pantalla completa">
        {#if completa}<Minimize size={18} />{:else}<Maximize size={18} />{/if}
      </button>
      <button class="boton-barra" onclick={() => (opciones = true)} aria-label="Opciones de la pantalla" title="Opciones">
        <SlidersHorizontal size={18} />
      </button>
    </div>
  </header>

  {#if superpuesta && !barraVisible}
    <button class="tirador" onclick={mostrarBarra} aria-label="Mostrar la barra"><ChevronDown size={16} /></button>
  {/if}

  <div class="escenario">
    <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
    <div
      class="area" bind:this={area} tabindex="0" role="application" aria-label="Pantalla de {nombrePC}"
      style:cursor={ratonEncima ? cursorCss : 'default'}
      onkeydown={alPulsar} onkeyup={alSoltar}
      onfocus={() => (enfocada = true)} onblur={() => (enfocada = false)}
      onpointerenter={(e) => { if (e.pointerType === 'mouse') ratonEncima = true; }}
      onpointerdown={(e) => { if (e.pointerType !== 'mouse') ratonEncima = false; }}
      onpointerleave={(e) => { if (e.pointerType === 'mouse') ratonEncima = false; }}
    >
      <div class="lienzo" class:visible={hayImagen} class:atenuado={estado === 'reconectando' || estado === 'cerrado'}
        style:left="{base.x}px" style:top="{base.y}px" style:width="{base.w}px" style:height="{base.h}px"
        style:transform="translate({vista.tx}px, {vista.ty}px) scale({vista.escala})">
        <canvas bind:this={canvas} width="16" height="9"></canvas>
      </div>
      <Cursor x={curPx.x} y={curPx.y} forma={cursorPC.f} visible={verCursor} tam={tamCursor} />
      {#each marcas as m (m.id)}
        <span class="marca {m.tipo}" style:left="{m.x}px" style:top="{m.y}px"></span>
      {/each}
    </div>

    <textarea
      bind:this={campo} class="captura" aria-label="Escribir en el PC"
      autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="enter" inputmode="text"
      onfocus={() => (tecladoMovil = true)} onblur={() => (tecladoMovil = false)}
    ></textarea>

    {#if grabando}
      <div class="chip grabando" role="status">
        <span class="rec"></span> Grabando macro · <span class="numeros">{Math.round((tienda.ahora * 1000 - grabandoDesde) / 1000)} s</span>
        <button onclick={alternarGrabar}>Terminar</button>
      </div>
    {/if}

    {#if vista.escala > 1.01}
      <button class="chip chip-zoom" onclick={() => ponerVista({ escala: 1, tx: 0, ty: 0 })} aria-label="Quitar el zoom">
        <ZoomOut size={14} /> {Math.round(vista.escala * 100)} %
      </button>
    {/if}

    {#if tactil && hayImagen && estado === 'viendo' && !teclas && !completa && vista.escala <= 1.01 && tamArea.h - (base.y + base.h) > 150}
      <div class="girar" style:top="{base.y + base.h + 26}px">
        <button onclick={alternarCompleta}><Smartphone size={16} class="rota" /> Girar y ver en grande</button>
        <small>o pellizca la imagen para ampliarla</small>
      </div>
    {/if}

    {#if prefs.stats && stats && video && hayImagen && estado !== 'cerrado'}
      <div class="stats" aria-hidden="true">
        <span>{video.motor}</span>
        <span>{video.ancho}×{video.alto} · {stats.pintados} fps</span>
        <span>{(stats.kbps / 1000).toLocaleString('es', { maximumFractionDigits: 1 })} Mbit/s · {stats.rtt} ms</span>
        <span>calidad {video.nivel}{prefs.calidad === 'auto' ? ' (auto)' : ''}</span>
      </div>
    {/if}

    {#if hayImagen && !control && !soloVerCerrado && estado !== 'cerrado'}
      <div class="chip solo-ver" role="status">
        <Eye size={14} /> Solo ver: el PC no deja usar su ratón ni su teclado
        <button onclick={() => (soloVerCerrado = true)} aria-label="Cerrar aviso">×</button>
      </div>
    {/if}

    {#if !tactil && hayImagen && control && !enfocada && estado === 'viendo'}
      <button class="chip pista" onclick={() => area?.focus({ preventScroll: true })}>
        <Keyboard size={14} /> Haz clic en la pantalla para usar tu teclado
      </button>
    {/if}

    {#if estado === 'cerrado' && cierre}
      <div class="capa-estado">
        <div class="tarjeta-estado">
          <div class="icono-estado" class:peligro={cierre.codigo !== 4409}>
            {#if cierre.codigo === 4409}<Unplug size={26} />{:else if cierre.codigo === 4429}<Users size={26} />{:else if cierre.codigo === 4500}<MonitorOff size={26} />{:else}<ShieldOff size={26} />{/if}
          </div>
          <h2>{cierre.titulo}</h2>
          <p>{cierre.texto}</p>
          <div class="botones">
            <Boton variante="primario" icono={RefreshCw} onclick={reconectar}>Volver a conectar</Boton>
            <Boton variante="fantasma" icono={House} onclick={() => (location.hash = '#/inicio')}>Ir al inicio</Boton>
          </div>
        </div>
      </div>
    {:else if !hayImagen}
      <div class="capa-estado">
        <div class="cargando">
          <div class="logo-anillo"><span class="anillo"></span><Logo tam={40} /></div>
          <p>Conectando con la pantalla de <strong>{nombrePC}</strong>…</p>
          <small>{estado === 'reconectando' ? 'Se ha cortado. Volviendo a conectar…' : 'Un momento'}</small>
        </div>
      </div>
    {:else if estado === 'reconectando'}
      <div class="chip reconectando" role="status"><LoaderCircle size={14} class="gira" /> Reconectando…</div>
    {/if}
  </div>

  {#if teclas && control}
    <BarraTeclas {pegados} {tactil} tecladoAbierto={tecladoMovil} {alTecla} {alMod}
      alTecladoMovil={alternarTecladoMovil} alEscribir={() => (escribir = true)} />
  {/if}
</div>

<Hoja bind:abierta={opciones} titulo="Pantalla remota" subtitulo={video ? `${video.motor} · ${video.ancho}×${video.alto}` : undefined} ancho={480}>
  <div class="opciones">
    <section>
      <h3>Calidad de imagen</h3>
      <Segmentado opciones={OPC_CALIDAD} valor={prefs.calidad} alCambiar={cambiarCalidad} ancho tam="s" etiqueta="Calidad" />
      <p class="ayuda">«Auto» ajusta la nitidez a tu conexión para que siempre vaya fluido.</p>
    </section>
    <section>
      <h3>Fluidez</h3>
      <Segmentado opciones={OPC_FPS} valor={String(prefs.fps)} alCambiar={cambiarFps} ancho tam="s" etiqueta="Imágenes por segundo" />
    </section>
    {#if opcMonitores.length > 1}
      <section>
        <h3>Pantalla del PC</h3>
        <Segmentado opciones={opcMonitores} valor={String(video?.monitor ?? hola?.monitor ?? 1)} alCambiar={cambiarMonitor} ancho tam="s" etiqueta="Monitor" />
      </section>
    {/if}
    {#if tactil && control}
      <section>
        <h3>Manejo con el dedo</h3>
        <Segmentado opciones={OPC_MODO} valor={prefs.modo} alCambiar={cambiarModo} ancho tam="s" etiqueta="Modo táctil" />
        <p class="ayuda">{prefs.modo === 'tocar' ? 'Tocar: tocas donde quieres hacer clic, como en una pantalla táctil.' : 'Ratón: el dedo mueve el puntero como el touchpad de un portátil.'}</p>
      </section>
    {/if}
    <section class="interruptores">
      <Interruptor etiqueta="Ver datos de la conexión" ayuda="Formato, fps, velocidad y retraso, encima de la imagen." bind:activo={prefs.stats} />
    </section>
    <div class="acciones-opc">
      <Boton icono={Sparkles} onclick={() => { visor?.pedirClave(); opciones = false; }}>Imagen nítida ya</Boton>
      <Boton icono={Camera} onclick={guardarCaptura} deshabilitado={!hayImagen}>Guardar captura</Boton>
      <Boton icono={CircleHelp} onclick={() => { opciones = false; ayuda = true; }}>Cómo se maneja</Boton>
      <Boton icono={RefreshCw} onclick={() => { opciones = false; reconectar(); }}>Volver a conectar</Boton>
    </div>
  </div>
</Hoja>

<Hoja bind:abierta={escribir} titulo="Escribir en el PC" subtitulo="Se escribe donde esté el cursor de texto del PC. Puedes dictar con el micrófono del teclado." ancho={520}>
  <!-- svelte-ignore a11y_autofocus -->
  <div class="escribir-voz">
    <textarea class="texto-largo" bind:value={textoEscribir} rows="5" placeholder={parcialEscribir || 'Escribe o dicta aquí…'} autofocus></textarea>
    <div class="micro"><BotonMicro tam={42} alTexto={(t) => (textoEscribir = juntar(textoEscribir, t))} bind:parcial={parcialEscribir} /></div>
  </div>
  <Interruptor etiqueta="Pulsar Intro al terminar" bind:activo={conIntro} />
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (escribir = false)}>Cancelar</Boton>
    <Boton variante="primario" icono={Send} onclick={enviarTexto} deshabilitado={!textoEscribir}>Escribir en el PC</Boton>
  {/snippet}
</Hoja>

<Hoja bind:abierta={herramientas} titulo="Botones rápidos" subtitulo="Para hacer cosas en el PC con un toque." ancho={520}>
  <div class="herramientas">
    <div class="atajos-herr">
      {#if control}
        <button class:grabando onclick={alternarGrabar}>
          <span class="h-icono rojo"><Circle size={16} fill={grabando ? 'currentColor' : 'none'} /></span>
          <span><strong>{grabando ? 'Terminar la grabación' : 'Grabar una macro'}</strong><small>Lo que hagas aquí, para repetirlo</small></span>
        </button>
      {/if}
      <button onclick={() => { herramientas = false; tienda.hojaPortapapeles = true; }}>
        <span class="h-icono"><ClipboardList size={17} /></span>
        <span><strong>Portapapeles</strong><small>Copiar y pegar con el PC</small></span>
      </button>
    </div>
    <BotonesRapidos compacto />
  </div>
</Hoja>

<Hoja bind:abierta={ayuda} titulo="Cómo se maneja" ancho={520} alCerrar={cerrarAyuda}>
  {#if tactil}
    <Segmentado opciones={OPC_MODO} valor={prefs.modo} alCambiar={(m) => (prefs.modo = m)} ancho tam="s" etiqueta="Modo táctil" />
    <ul class="gestos">
      {#if prefs.modo === 'tocar'}
        <li><b>Toca</b><span>Clic donde tocas</span></li>
        <li><b>Toca dos veces</b><span>Doble clic</span></li>
      {:else}
        <li><b>Desliza un dedo</b><span>Mueve el puntero (más rápido si vas rápido)</span></li>
        <li><b>Toca</b><span>Clic donde está el puntero</span></li>
      {/if}
      <li><b>Mantén y suelta</b><span>Clic derecho</span></li>
      <li><b>Mantén y mueve</b><span>Arrastrar: seleccionar, mover ventanas…</span></li>
      {#if prefs.modo === 'tocar'}
        <li><b>Desliza un dedo</b><span>Desplazar la página (con zoom: mover la vista)</span></li>
      {/if}
      <li><b>Desliza dos dedos</b><span>Desplazar la página</span></li>
      <li><b>Toca con dos dedos</b><span>Clic derecho</span></li>
      <li><b>Pellizca</b><span>Zoom para ver los detalles</span></li>
      <li><b>Toca con tres dedos</b><span>Sacar el teclado</span></li>
    </ul>
    <p class="ayuda">En la barra de teclas, <b>Ctrl</b>, <b>Alt</b>, <b>⇧</b> y <b>⊞</b> se quedan marcadas para la siguiente tecla; tócalas dos veces para dejarlas fijas.</p>
  {:else}
    <ul class="gestos">
      <li><b>Ratón</b><span>Funciona igual que en el PC: clic, clic derecho, arrastrar y rueda</span></li>
      <li><b>Teclado</b><span>Haz clic en la pantalla y escribe: los atajos (Ctrl+C, Ctrl+V…) van al PC</span></li>
      <li><b>Ctrl + rueda</b><span>Zoom de la imagen (o pellizca en el touchpad)</span></li>
      <li><b>Pantalla completa</b><span>Captura también Alt+Tab, la tecla Windows y Esc (mantén Esc para salir)</span></li>
    </ul>
  {/if}
  {#snippet pie()}
    <Boton variante="primario" onclick={cerrarAyuda}>Entendido</Boton>
  {/snippet}
</Hoja>

<style>
  .pantalla { position: relative; display: flex; flex-direction: column; height: 100%; background: #05060a; overflow: hidden; }

  /* ------------------------------------------------------------ barra superior ---- */
  .barra {
    position: relative; z-index: 10; display: flex; align-items: center; gap: 8px; flex-shrink: 0;
    min-height: 58px; padding: var(--seguro-arriba) 10px 0 8px; background: rgba(13, 15, 21, 0.88);
    backdrop-filter: blur(22px) saturate(1.4); -webkit-backdrop-filter: blur(22px) saturate(1.4);
    border-bottom: 1px solid var(--borde); transition: transform var(--suave), opacity var(--suave);
  }
  .superpuesta .barra { position: absolute; top: 0; left: 0; right: 0; }
  .superpuesta .barra.escondida { transform: translateY(-105%); opacity: 0; pointer-events: none; }
  .titulo { display: flex; flex-direction: column; min-width: 0; flex: 1; line-height: 1.25; }
  .nombre { display: flex; align-items: center; gap: 8px; font-weight: 620; font-size: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .sub { font-size: 12px; color: var(--texto-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-variant-numeric: tabular-nums; }
  .acciones { display: flex; align-items: center; gap: 2px; flex-shrink: 0; }
  .boton-barra {
    display: grid; place-items: center; width: 40px; height: 40px; border: 0; border-radius: 12px; background: none;
    color: var(--texto-2); transition: background var(--rapido), color var(--rapido); text-decoration: none;
  }
  .boton-barra:hover { background: var(--superficie-2); color: var(--texto); }
  .boton-barra.activo { color: var(--acento); background: var(--acento-suave); }
  .volver { color: var(--texto); }
  /* la flecha solo hace falta cuando no está la barra lateral (móvil, también en horizontal) */
  @media (min-width: 761px) and (pointer: fine), (min-width: 761px) and (min-height: 521px) {
    .volver { display: none; }
    .barra { padding-left: 18px; }
  }
  .chip-ia {
    display: flex; align-items: center; gap: 7px; flex-shrink: 0; height: 32px; padding: 0 12px 0 9px; border-radius: 99px;
    border: 1px solid rgba(239, 68, 68, 0.35); background: rgba(239, 68, 68, 0.12); color: #fca5a5; font: 600 12.5px var(--letra);
  }
  .anillo-ia {
    width: 14px; height: 14px; border-radius: 50%;
    background: conic-gradient(from var(--angulo), var(--acento), var(--acento-2), transparent 70%);
    -webkit-mask: radial-gradient(circle, transparent 4px, #000 4.5px); mask: radial-gradient(circle, transparent 4px, #000 4.5px);
    animation: brillo-borde 1.1s linear infinite;
  }
  @media (max-width: 480px) { .chip-ia .txt { display: none; } }
  .tirador {
    position: absolute; z-index: 9; top: calc(6px + var(--seguro-arriba)); left: 50%; translate: -50% 0;
    display: grid; place-items: center; width: 54px; height: 22px; border-radius: 99px; border: 1px solid var(--borde-2);
    background: rgba(20, 24, 32, 0.72); color: var(--texto-2); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
  }

  /* ------------------------------------------------------------------ imagen ---- */
  .escenario { position: relative; flex: 1; min-height: 0; }
  .area {
    position: absolute; inset: 0; overflow: hidden; outline: none; touch-action: none;
    user-select: none; -webkit-user-select: none; -webkit-touch-callout: none;
    background: radial-gradient(120% 90% at 50% 40%, #0c1019 0%, #05060a 70%);
  }
  .lienzo {
    position: absolute; transform-origin: 0 0; will-change: transform; opacity: 0; transition: opacity 320ms ease, filter 320ms;
    box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.05), 0 30px 90px -24px rgba(0, 0, 0, 0.95);
  }
  .lienzo.visible { opacity: 1; }
  .lienzo.atenuado { filter: saturate(0.4) brightness(0.55); }
  .lienzo canvas { display: block; width: 100%; height: 100%; background: #000; }

  .captura {
    position: absolute; left: 0; bottom: 0; width: 1px; height: 1px; opacity: 0; border: 0; padding: 0; resize: none;
    font-size: 16px; color: transparent; background: transparent; caret-color: transparent; pointer-events: none;
  }

  .marca { position: absolute; z-index: 5; pointer-events: none; width: 44px; height: 44px; margin: -22px 0 0 -22px; border-radius: 50%; }
  .marca.toque { background: rgba(34, 211, 238, 0.32); animation: onda 480ms ease-out forwards; }
  .marca.derecho { border: 2px solid var(--acento-2); background: rgba(139, 92, 246, 0.25); animation: onda 520ms ease-out forwards; }
  .marca.mantener { border: 2.5px solid var(--acento); animation: cerrar-anillo 650ms ease-out forwards; }
  .marca.arrastrar { background: rgba(34, 211, 238, 0.25); border: 2px solid var(--acento); animation: onda 520ms ease-out forwards; }
  @keyframes onda { from { transform: scale(0.35); opacity: 1; } to { transform: scale(1.5); opacity: 0; } }
  @keyframes cerrar-anillo { from { transform: scale(1.6); opacity: 0; } 40% { opacity: 1; } to { transform: scale(1); opacity: 0; } }

  /* -------------------------------------------------------------------- chips ---- */
  .chip {
    position: absolute; z-index: 7; display: flex; align-items: center; gap: 7px; height: 32px; padding: 0 12px;
    border-radius: 99px; border: 1px solid var(--borde-2); background: rgba(16, 19, 26, 0.82); color: var(--texto);
    font: 560 12.5px var(--letra); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
    animation: aparecer var(--suave) both;
  }
  .chip-zoom { right: 12px; bottom: 12px; font-variant-numeric: tabular-nums; }
  .superpuesta .chip-zoom { bottom: calc(12px + var(--seguro-abajo)); }
  .reconectando { top: 12px; left: 50%; translate: -50% 0; color: var(--aviso); }
  .superpuesta .reconectando { top: calc(40px + var(--seguro-arriba)); }
  .solo-ver { left: 50%; bottom: 14px; translate: -50% 0; max-width: calc(100% - 24px); color: var(--texto-2); white-space: nowrap; overflow: hidden; }
  .solo-ver button { border: 0; background: none; color: var(--texto-3); font-size: 17px; padding: 0 0 0 4px; }
  .pista { left: 50%; bottom: 14px; translate: -50% 0; color: var(--texto-2); }
  .pista:hover { color: var(--texto); border-color: rgba(34, 211, 238, 0.4); }
  .girar {
    position: absolute; z-index: 6; left: 0; right: 0; display: flex; flex-direction: column; align-items: center; gap: 8px;
    animation: aparecer var(--suave) both; pointer-events: none;
  }
  .girar button {
    pointer-events: auto; display: flex; align-items: center; gap: 9px; height: 40px; padding: 0 18px; border-radius: 99px;
    border: 1px solid var(--borde-2); background: var(--superficie); color: var(--texto); font: 560 14px var(--letra);
  }
  .girar button:active { background: var(--superficie-2); }
  .girar :global(.rota) { color: var(--acento); animation: rotar-movil 2.8s ease-in-out infinite; }
  .girar small { color: var(--texto-3); font-size: 12.5px; }
  @keyframes rotar-movil { 0%, 30% { transform: rotate(0); } 55%, 85% { transform: rotate(-90deg); } 100% { transform: rotate(0); } }
  .stats {
    position: absolute; z-index: 7; top: 10px; left: 10px; display: flex; flex-direction: column; gap: 1px; padding: 8px 10px;
    border-radius: 10px; background: rgba(5, 6, 10, 0.72); border: 1px solid var(--borde); pointer-events: none;
    font: 500 11.5px/1.45 var(--mono); color: #b7f4ff; font-variant-numeric: tabular-nums; backdrop-filter: blur(8px);
  }
  .superpuesta .stats { top: calc(10px + var(--seguro-arriba)); }

  /* -------------------------------------------------------- capas de estado ---- */
  .capa-estado { position: absolute; inset: 0; z-index: 8; display: grid; place-items: center; padding: 24px; }
  .cargando { display: flex; flex-direction: column; align-items: center; gap: 10px; text-align: center; animation: aparecer var(--suave) both; }
  .cargando p { margin: 10px 0 0; font-size: 15px; color: var(--texto-2); }
  .cargando p strong { color: var(--texto); font-weight: 600; }
  .cargando small { color: var(--texto-3); font-size: 12.5px; }
  .logo-anillo { position: relative; display: grid; place-items: center; width: 84px; height: 84px; }
  .logo-anillo .anillo {
    position: absolute; inset: 0; border-radius: 50%;
    background: conic-gradient(from var(--angulo), var(--acento), var(--acento-2), transparent 65%);
    -webkit-mask: radial-gradient(circle, transparent 39px, #000 40px); mask: radial-gradient(circle, transparent 39px, #000 40px);
    animation: brillo-borde 1.2s linear infinite;
  }
  .tarjeta-estado {
    max-width: 400px; padding: 28px 26px 22px; border-radius: var(--radio-l); text-align: center;
    background: rgba(19, 22, 30, 0.92); border: 1px solid var(--borde-2); box-shadow: var(--sombra);
    backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px); animation: aparecer var(--suave) both;
  }
  .icono-estado {
    display: grid; place-items: center; width: 56px; height: 56px; margin: 0 auto 14px; border-radius: 18px;
    background: var(--acento-suave); color: var(--acento);
  }
  .icono-estado.peligro { background: var(--aviso-suave); color: var(--aviso); }
  .tarjeta-estado h2 { margin: 0 0 6px; font-size: 18px; letter-spacing: -0.02em; }
  .tarjeta-estado p { margin: 0 0 18px; color: var(--texto-2); font-size: 14px; }
  .botones { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; }

  :global(.gira) { animation: girar 0.9s linear infinite; }

  /* ---------------------------------------------------------------- hojas ---- */
  .opciones { display: flex; flex-direction: column; gap: 20px; }
  .opciones h3 { margin: 0 0 9px; font-size: 12px; font-weight: 620; letter-spacing: 0.06em; text-transform: uppercase; color: var(--texto-3); }
  .ayuda { margin: 8px 2px 0; font-size: 13px; color: var(--texto-3); }
  .acciones-opc { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  @media (max-width: 420px) { .acciones-opc { grid-template-columns: 1fr; } }
  .texto-largo {
    width: 100%; min-height: 130px; margin-bottom: 14px; padding: 12px 14px; border-radius: var(--radio-s); resize: vertical;
    background: var(--superficie); border: 1px solid var(--borde-2); color: var(--texto); font: 15px/1.5 var(--letra);
  }
  .texto-largo:focus { outline: none; border-color: rgba(34, 211, 238, 0.5); box-shadow: var(--anillo); }
  .escribir-voz { position: relative; }
  .escribir-voz .texto-largo { padding-right: 60px; }
  .escribir-voz .micro { position: absolute; right: 10px; bottom: 26px; }
  .grabando { top: 12px; left: 50%; translate: -50% 0; padding: 0 5px 0 12px; border-color: rgba(239, 68, 68, 0.45); }
  .superpuesta .grabando { top: calc(40px + var(--seguro-arriba)); }
  .grabando .rec { width: 9px; height: 9px; border-radius: 50%; background: #ef4444; box-shadow: 0 0 10px #ef4444; animation: latido 1s ease-in-out infinite; }
  .grabando button { height: 24px; margin-left: 4px; padding: 0 11px; border: 0; border-radius: 99px; background: #ef4444; color: #fff; font: 600 12px var(--letra); }
  .herramientas { display: flex; flex-direction: column; gap: 16px; }
  .atajos-herr { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 8px; }
  .atajos-herr button {
    display: flex; align-items: center; gap: 12px; padding: 12px; border-radius: 14px; border: 1px solid var(--borde-2);
    background: var(--fondo-2); color: var(--texto); text-align: left;
  }
  .atajos-herr button:hover { border-color: rgba(34, 211, 238, 0.4); }
  .atajos-herr button.grabando { position: static; translate: none; border-color: rgba(239, 68, 68, 0.5); }
  .atajos-herr strong { display: block; font-size: 14px; font-weight: 580; }
  .atajos-herr small { display: block; font-size: 12px; color: var(--texto-3); }
  .h-icono { flex: none; display: grid; place-items: center; width: 36px; height: 36px; border-radius: 11px; background: var(--acento-suave); color: var(--acento); }
  .h-icono.rojo { background: rgba(239, 68, 68, 0.14); color: #ef4444; }
  .gestos { list-style: none; margin: 14px 0 4px; padding: 0; display: flex; flex-direction: column; }
  .gestos li { display: flex; justify-content: space-between; gap: 16px; padding: 10px 2px; border-bottom: 1px solid var(--borde); font-size: 14px; }
  .gestos li:last-child { border-bottom: 0; }
  .gestos b { font-weight: 600; white-space: nowrap; }
  .gestos span { color: var(--texto-2); text-align: right; }
</style>
