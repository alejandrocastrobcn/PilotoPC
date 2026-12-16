<script lang="ts">
  // Ver y manejar un móvil desde el PC: su pantalla en directo y el ratón y el teclado del PC como dedo.
  import { onMount } from 'svelte';
  import {
    ChevronLeft, Triangle, Circle, Square, BellDot, PanelTopOpen, Volume2, Volume1, VolumeX, Sun, Lock, Camera, Power,
    Keyboard, ImageDown, ScreenShareOff, LoaderCircle, RefreshCw, Hand, Send, TabletSmartphone,
  } from '@lucide/svelte';
  import { tienda, type MovilEspejo } from '../../lib/tienda.svelte';
  import { api } from '../../lib/api';
  import { rutas } from '../../lib/rutas.svelte';
  import { Visor, codecsDisponibles, type EstadoVisor, type Cierre, type InfoVideo, type Stats, type Calidad } from '../../lib/pantalla/visor';
  import Punto from '../../lib/ui/Punto.svelte';
  import Boton from '../../lib/ui/Boton.svelte';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Segmentado from '../../lib/ui/Segmentado.svelte';

  let { id, movil }: { id: string; movil: MovilEspejo | null } = $props();

  interface InfoMovil { ancho?: number; alto?: number; modelo?: string; android?: number; app?: string; toques?: boolean; bloqueado?: boolean }

  // ------------------------------------------------------------ preferencias ----
  const CLAVE = 'pilotopc.movil';
  function leerCalidad(): Calidad {
    try {
      return (JSON.parse(localStorage.getItem(CLAVE) || '{}').calidad as Calidad) || 'auto';
    } catch {
      return 'auto';
    }
  }
  let calidad = $state<Calidad>(leerCalidad());
  function cambiarCalidad(c: Calidad) {
    calidad = c;
    try {
      localStorage.setItem(CLAVE, JSON.stringify({ calidad: c }));
    } catch {
      /* nada */
    }
    visor?.configurar({ calidad: c });
  }

  // ------------------------------------------------------------------ estado ----
  let area: HTMLDivElement | undefined = $state();
  let canvas: HTMLCanvasElement | undefined = $state();
  let campo: HTMLTextAreaElement | undefined = $state();      // recoge lo que se escribe (tildes, ñ, emojis, IME…)
  let estado = $state<EstadoVisor>('conectando');
  let cierre = $state<Cierre | null>(null);
  let conectado = $state<boolean | null>(null);     // null = aún no lo sé
  let info = $state<InfoMovil>({});
  let control = $state(true);
  let nombre = $state('');
  let video = $state<InfoVideo | null>(null);
  let stats = $state<Stats | null>(null);
  let hayImagen = $state(false);
  let enfocado = $state(false);
  let tam = $state({ w: 0, h: 0 });
  let pedido = $state<{ abierta: boolean; aviso: boolean; cuando: number } | null>(null);
  let pidiendo = $state(false);
  let seFue = $state(false);                       // compartía y se ha cortado
  let escribir = $state(false);
  let textoEscribir = $state('');
  let marcas = $state<{ id: number; x: number; y: number }[]>([]);

  let visor: Visor | null = null;
  let idMarca = 0;

  const nombreMovil = $derived(nombre || movil?.nombre || 'el móvil');
  const calidadRed = $derived(!stats ? 'apagado' : stats.rtt < 90 && stats.atasco < 0.2 ? 'ok' : stats.rtt < 250 ? 'aviso' : 'error');
  const sub = $derived(
    estado === 'cerrado' ? 'Desconectado'
      : conectado === false ? (seFue ? 'Se ha desconectado' : 'Esperando al móvil…')
      : !hayImagen ? 'Conectando…'
      : estado === 'reconectando' ? 'Reconectando…'
      : `${video?.tipo === 'jpeg' ? 'Imágenes' : 'H.264'}${stats ? ` · ${stats.pintados} fps · ${stats.rtt} ms` : ''}${control ? '' : ' · solo ver'}`,
  );
  // proporción de la pantalla del móvil (vertical por defecto)
  const proporcion = $derived.by(() => {
    const w = video?.mon_ancho || info.ancho || 1080;
    const h = video?.mon_alto || info.alto || 2340;
    return { w, h };
  });
  const telefono = $derived.by(() => {
    const { w, h } = tam;
    if (!w || !h) return { w: 0, h: 0 };
    const s = Math.min(w / proporcion.w, h / proporcion.h);
    return { w: Math.floor(proporcion.w * s), h: Math.floor(proporcion.h * s) };
  });

  const CIERRES: Record<number, Omit<Cierre, 'codigo'>> = {
    4401: { titulo: 'Sin permiso', texto: 'Ese móvil (o este dispositivo) ya no está vinculado. Vuelve a vincularlo desde Dispositivos.', reintentar: false },
    4403: { titulo: 'El acceso desde el móvil está apagado', texto: 'Para manejar el móvil, enciéndelo en Dispositivos › Acceso desde el móvil.', reintentar: false },
    4404: { titulo: 'Ese móvil no está vinculado', texto: 'Vincúlalo desde Dispositivos y vuelve a intentarlo.', reintentar: false },
    4409: { titulo: 'Abierto en otra ventana', texto: 'Este móvil se está manejando desde otra ventana o desde otro navegador.', reintentar: false },
  };

  // ------------------------------------------------------------- pedir/parar ----
  async function pedir() {
    pidiendo = true;
    try {
      const r = await api<{ ok: boolean; ya?: boolean; repetido?: boolean; abierta?: boolean; aviso?: boolean }>('POST', '/api/espejo/pedir', { movil: id });
      if (!r.ya && !r.repetido) pedido = { abierta: !!r.abierta, aviso: !!r.aviso, cuando: Date.now() };
    } catch (e) {
      tienda.avisar('error', 'No se pudo avisar al móvil', (e as Error).message);
    } finally {
      pidiendo = false;
    }
  }

  async function dejarDeCompartir() {
    await tienda.hacer('POST', '/api/espejo/parar', { movil: id }, 'El móvil ha dejado de compartir');
  }

  function reconectar() {
    cierre = null;
    visor?.conectar();
  }

  // ------------------------------------------------------------- hacia el móvil ----
  function enviar(o: Record<string, unknown>) {
    visor?.enviar(o);
  }

  function enfocar() {
    campo?.focus({ preventScroll: true });
  }

  function boton(b: string) {
    soltarTexto();
    enviar({ t: 'boton', b });
    enfocar();
  }

  function tecla(k: string) {
    soltarTexto();
    enviar({ t: 'tecla', k });
  }

  // el texto se junta un momento: «hola» va en un mensaje y no en cuatro
  let bufTexto = '';
  let temporizadorTexto: ReturnType<typeof setTimeout> | null = null;
  function escribirTexto(t: string) {
    bufTexto += t;
    if (!temporizadorTexto) temporizadorTexto = setTimeout(soltarTexto, 30);
  }
  function soltarTexto() {
    if (temporizadorTexto) {
      clearTimeout(temporizadorTexto);
      temporizadorTexto = null;
    }
    const t = bufTexto;
    bufTexto = '';
    for (let i = 0; i < t.length; i += 1500) enviar({ t: 'texto', texto: t.slice(i, i + 1500) });
  }

  function enviarEscrito() {
    const t = textoEscribir.replace(/\r\n?/g, '\n');
    if (!t) return;
    escribirTexto(t);
    soltarTexto();
    textoEscribir = '';
    escribir = false;
    tienda.avisar('ok', 'Escrito en el móvil', undefined, 2200);
  }

  // ------------------------------------------------------------------- ratón ----
  const clamp = (v: number) => Math.min(1, Math.max(0, v));
  function punto(e: { clientX: number; clientY: number }) {
    const r = canvas!.getBoundingClientRect();
    return { x: clamp((e.clientX - r.left) / r.width), y: clamp((e.clientY - r.top) / r.height) };
  }
  const r5 = (v: number) => Math.round(v * 100000) / 100000;

  let dedo: number | null = null;
  let moverPendiente: { x: number; y: number } | null = null;
  let ultimoMover = 0;
  let temporizadorMover: ReturnType<typeof setTimeout> | null = null;

  function toque(a: string, p?: { x: number; y: number }) {
    enviar(p ? { t: 'toque', a, x: r5(p.x), y: r5(p.y) } : { t: 'toque', a });
  }

  function soltarMover() {
    if (temporizadorMover) {
      clearTimeout(temporizadorMover);
      temporizadorMover = null;
    }
    const p = moverPendiente;
    if (!p || dedo === null) return;
    moverPendiente = null;
    ultimoMover = performance.now();
    toque('mover', p);
  }

  function alBajar(e: PointerEvent) {
    enfocar();
    if (e.pointerType === 'mouse' && e.button === 2) {
      e.preventDefault();
      boton('atras');
      return;
    }
    if (e.pointerType === 'mouse' && e.button === 1) {
      e.preventDefault();
      boton('inicio');
      return;
    }
    if (e.button !== 0 || dedo !== null || !canvas || !hayImagen) return;
    e.preventDefault();
    soltarTexto();
    dedo = e.pointerId;
    canvas.setPointerCapture(e.pointerId);
    const p = punto(e);
    toque('abajo', p);
    const idm = ++idMarca;
    marcas = [...marcas.slice(-4), { id: idm, ...p }];
    setTimeout(() => (marcas = marcas.filter((m) => m.id !== idm)), 520);
  }

  function alMover(e: PointerEvent) {
    if (e.pointerId !== dedo) return;
    moverPendiente = punto(e);
    const ahora = performance.now();
    if (ahora - ultimoMover >= 16) soltarMover();
    else if (!temporizadorMover) temporizadorMover = setTimeout(soltarMover, 16 - (ahora - ultimoMover));
  }

  function alSubir(e: PointerEvent) {
    if (e.pointerId !== dedo) return;
    soltarMover();
    toque('arriba', punto(e));
    dedo = null;
  }

  function alCancelar(e: PointerEvent) {
    if (e.pointerId !== dedo) return;
    moverPendiente = null;
    toque('cancelar');
    dedo = null;
  }

  // rueda = desplazar (con el dedo); Ctrl + rueda (o pellizcar en el touchpad) = zoom
  let ruedaPasos = 0;
  let ruedaEn = { x: 0.5, y: 0.5 };
  let temporizadorRueda: ReturnType<typeof setTimeout> | null = null;
  let zoomFactor = 1;
  let temporizadorZoom: ReturnType<typeof setTimeout> | null = null;

  function alRueda(e: WheelEvent) {
    if (!canvas || !hayImagen || e.target !== canvas) return;
    e.preventDefault();
    const p = punto(e);
    const pasos = e.deltaMode === 1 ? e.deltaY / 3 : e.deltaMode === 2 ? e.deltaY : e.deltaY / 100;
    if (e.ctrlKey) {
      zoomFactor = Math.min(3, Math.max(0.3, zoomFactor * Math.exp(-pasos * 0.35)));
      ruedaEn = p;
      if (temporizadorZoom) clearTimeout(temporizadorZoom);
      temporizadorZoom = setTimeout(() => {
        temporizadorZoom = null;
        const f = zoomFactor;
        zoomFactor = 1;
        if (Math.abs(f - 1) > 0.04) enviar({ t: 'zoom', x: r5(ruedaEn.x), y: r5(ruedaEn.y), factor: Math.round(f * 1000) / 1000 });
      }, 140);
      return;
    }
    ruedaPasos += pasos;
    ruedaEn = p;
    if (!temporizadorRueda) {
      temporizadorRueda = setTimeout(() => {
        temporizadorRueda = null;
        const n = ruedaPasos;
        ruedaPasos = 0;
        if (Math.abs(n) >= 0.05) enviar({ t: 'rueda', x: r5(ruedaEn.x), y: r5(ruedaEn.y), dy: Math.round(n * 100) / 100 });
      }, 60);
    }
  }

  // ----------------------------------------------------------------- teclado ----
  const TECLAS: Record<string, string> = {
    Backspace: 'borrar', Delete: 'suprimir', ArrowLeft: 'izquierda', ArrowRight: 'derecha', Home: 'inicio_linea',
    End: 'fin_linea', Enter: 'intro', Tab: 'tab', Escape: 'esc',
  };

  // Las letras las escribe el propio navegador en un campo escondido (así valen las tildes con tecla muerta,
  // AltGr, el teclado de emojis, los métodos de entrada…) y de ahí se mandan; aquí solo las teclas especiales.
  function alPulsar(e: KeyboardEvent) {
    if (!visor || e.isComposing || e.key === 'Process') return;
    const altGr = e.getModifierState?.('AltGraph') ?? false;
    const atajo = (e.ctrlKey || e.metaKey) && !altGr;
    if (atajo) {
      const k = e.code === 'KeyC' ? 'copiar' : e.code === 'KeyX' ? 'cortar' : e.code === 'KeyA' ? 'todo' : null;
      if (k) {
        e.preventDefault();
        tecla(k);
      } else if (e.code !== 'KeyV') {
        e.preventDefault();                         // nada de deshacer/negrita… en el campo escondido
      }
      return;                                       // Ctrl+V: lo hace «paste» (pega lo copiado en el PC)
    }
    const k = TECLAS[e.key];
    if (k) {
      e.preventDefault();
      if (k === 'esc') boton('atras');
      else tecla(k);
    }
  }

  function alEscribir(e: Event) {
    if ((e as InputEvent).isComposing || !campo) return;
    recoger();
  }

  function recoger() {
    if (!campo || !campo.value) return;
    const t = campo.value.replace(/\r\n?/g, '\n');
    campo.value = '';
    escribirTexto(t);
  }

  function alPegar(e: ClipboardEvent) {
    if (document.activeElement !== campo) return;
    const t = e.clipboardData?.getData('text/plain') ?? '';
    if (!t) return;
    e.preventDefault();
    escribirTexto(t.replace(/\r\n?/g, '\n'));
    soltarTexto();
  }

  // ------------------------------------------------------------------- otros ----
  async function guardarCaptura() {
    const b = await visor?.captura();
    if (!b) return;
    const a = document.createElement('a');
    const f = new Date();
    const dd = (n: number) => String(n).padStart(2, '0');
    a.href = URL.createObjectURL(b);
    a.download = `Móvil ${f.getFullYear()}-${dd(f.getMonth() + 1)}-${dd(f.getDate())} ${dd(f.getHours())}.${dd(f.getMinutes())}.${dd(f.getSeconds())}.png`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }

  function alMensaje(o: any) {
    if (o.t === 'movil') {
      const antes = conectado;
      conectado = !!o.conectado;
      if (o.info) info = o.info;
      if (typeof o.control === 'boolean') control = o.control;
      if (!conectado) {
        visor?.olvidar();
        hayImagen = false;
        video = null;
        stats = null;
        if (antes) seFue = true;
      } else {
        seFue = false;
        pedido = null;
      }
    }
  }

  // ---------------------------------------------------------------- arranque ----
  onMount(() => {
    if (!canvas || !area) return;
    const v = new Visor(canvas, {
      estado: (e, c) => {
        estado = e;
        cierre = c ?? null;
        if (e === 'viendo') hayImagen = true;
      },
      hola: (h: any) => {
        conectado = !!h.conectado;
        nombre = h.movil?.nombre ?? '';
        info = h.info ?? {};
        control = !!h.control;
        if (!conectado && !pedido) pedir();            // al abrir: avisar al móvil para que acepte
      },
      video: (i) => (video = i),
      stats: (s) => (stats = s),
      aviso: (t) => tienda.avisar('aviso', nombreMovil, t, 6000),
      primeraImagen: () => {
        hayImagen = true;
        enfocar();
      },
      otro: alMensaje,
    }, { ruta: '/ws/espejo?movil=' + encodeURIComponent(id), cierres: CIERRES });
    visor = v;
    v.calidad = calidad;
    codecsDisponibles().then((c) => {
      v.codecs = c.filter((x) => x === 'h264' || x === 'jpeg');
      v.conectar();
    });

    const a = area;
    // sitio para el móvil: el del área menos su relleno (los botones de abajo)
    const medir = () => {
      const cs = getComputedStyle(a);
      tam = {
        w: a.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight),
        h: a.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom),
      };
    };
    const ro = new ResizeObserver(medir);
    ro.observe(a);
    a.addEventListener('wheel', alRueda, { passive: false });
    document.addEventListener('paste', alPegar);
    return () => {
      soltarTexto();
      if (dedo !== null) toque('cancelar');
      v.cerrar();
      ro.disconnect();
      a.removeEventListener('wheel', alRueda);
      document.removeEventListener('paste', alPegar);
      for (const t of [temporizadorMover, temporizadorRueda, temporizadorZoom, temporizadorTexto]) if (t) clearTimeout(t);
    };
  });

  const LADO = [
    { b: 'notificaciones', etiqueta: 'Notificaciones', icono: BellDot },
    { b: 'ajustes', etiqueta: 'Ajustes rápidos', icono: PanelTopOpen },
    { b: 'subir_volumen', etiqueta: 'Subir volumen', icono: Volume2 },
    { b: 'bajar_volumen', etiqueta: 'Bajar volumen', icono: Volume1 },
    { b: 'silencio', etiqueta: 'Silencio', icono: VolumeX },
    { b: 'despertar', etiqueta: 'Encender pantalla', icono: Sun },
    { b: 'bloquear', etiqueta: 'Bloquear', icono: Lock },
    { b: 'captura', etiqueta: 'Captura en el móvil', icono: Camera },
    { b: 'apagar', etiqueta: 'Apagar…', icono: Power },
  ];
  const OPC_CALIDAD = [
    { valor: 'auto', etiqueta: 'Auto' }, { valor: 'alta', etiqueta: 'Alta' }, { valor: 'media', etiqueta: 'Media' },
    { valor: 'baja', etiqueta: 'Baja' },
  ] as { valor: Calidad; etiqueta: string }[];
</script>

<div class="ver">
  <header class="barra">
    <button class="boton-barra" onclick={() => rutas.ir('movil')} aria-label="Volver a la lista de móviles"><ChevronLeft size={22} /></button>
    <div class="titulo">
      <span class="nombre">
        <Punto estado={estado === 'cerrado' ? 'error' : hayImagen ? calidadRed : 'aviso'} latido={!hayImagen || estado === 'reconectando'} />
        {nombreMovil}
      </span>
      <span class="sub">{sub}</span>
    </div>
    <div class="acciones">
      <span class="solo-ancho"><Segmentado tam="s" opciones={OPC_CALIDAD} valor={calidad} alCambiar={cambiarCalidad} etiqueta="Calidad de imagen" /></span>
      <button class="boton-barra" onclick={() => (escribir = true)} title="Escribir un texto largo" aria-label="Escribir un texto"><Keyboard size={19} /></button>
      <button class="boton-barra" onclick={guardarCaptura} disabled={!hayImagen} title="Guardar la imagen en el PC" aria-label="Guardar la imagen en el PC"><ImageDown size={19} /></button>
      {#if conectado}
        <button class="boton-barra rojo" onclick={dejarDeCompartir} title="Que el móvil deje de compartir su pantalla" aria-label="Dejar de compartir"><ScreenShareOff size={19} /></button>
      {/if}
    </div>
  </header>

  {#if conectado && !control}
    <div class="banda" role="status">
      <Hand size={16} />
      <span>Ahora solo puedes mirar. Para tocar, en el móvil activa <strong>Ajustes › Accesibilidad › «PilotoPC · manejar desde el PC»</strong>.</span>
      <button onclick={() => enviar({ t: 'accesibilidad' })}>Abrirlo en el móvil</button>
    </div>
  {/if}

  <div class="cuerpo">
    <div class="escena">
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <div class="area" class:enfocado bind:this={area} oncontextmenu={(e) => e.preventDefault()}>
        <textarea class="campo" bind:this={campo} aria-label="Escribir en {nombreMovil}" autocomplete="off" autocapitalize="off"
          spellcheck="false" tabindex="0" onkeydown={alPulsar} oninput={alEscribir} oncompositionend={recoger}
          onfocus={() => (enfocado = true)} onblur={() => { enfocado = false; recoger(); soltarTexto(); }}></textarea>
        <div class="telefono" class:con-imagen={hayImagen} style="width: {telefono.w}px; height: {telefono.h}px">
          <canvas bind:this={canvas} class:visible={hayImagen} class:atenuado={estado === 'reconectando'}
            onpointerdown={alBajar} onpointermove={alMover} onpointerup={alSubir} onpointercancel={alCancelar}
            onauxclick={(e) => e.preventDefault()}></canvas>
          {#each marcas as m (m.id)}
            <span class="marca" style="left: {m.x * 100}%; top: {m.y * 100}%"></span>
          {/each}

          {#if cierre}
            <div class="capa">
              <strong>{cierre.titulo}</strong>
              <p>{cierre.texto}</p>
              {#if cierre.codigo === 4403 || cierre.codigo === 4404 || cierre.codigo === 4401}
                <Boton variante="secundario" tam="s" onclick={() => rutas.ir('dispositivos')}>Ir a Dispositivos</Boton>
              {:else}
                <Boton variante="primario" tam="s" icono={RefreshCw} onclick={reconectar}>Traerlo aquí</Boton>
              {/if}
            </div>
          {:else if conectado === false}
            <div class="capa">
              <span class="icono-capa"><TabletSmartphone size={28} /></span>
              <strong>{seFue ? 'El móvil se ha desconectado' : `Esperando a ${nombreMovil}`}</strong>
              {#if seFue}
                <p>Dejó de compartir la pantalla (o se quedó sin conexión). Si fue un corte, vuelve solo en unos segundos.</p>
              {:else if pedido && (pedido.abierta || (movil?.abierta && Date.now() - pedido.cuando < 180_000))}
                <p>En el móvil ha salido «… quiere manejar este móvil»: toca <strong>Permitir</strong>, acepta compartir la pantalla y aparecerá aquí.</p>
              {:else if pedido?.aviso}
                <p>Le he mandado un aviso: tócalo en el móvil y acepta «Compartir pantalla».</p>
              {:else if pedido}
                <p>Abre la app PilotoPC en el móvil y acepta «Compartir pantalla». (No se le pueden mandar avisos: actívalos en la app, Más › Esta app.)</p>
              {:else}
                <p>Avisando al móvil…</p>
              {/if}
              <Boton variante={seFue ? 'primario' : 'secundario'} tam="s" icono={Send} cargando={pidiendo} onclick={pedir}>
                {seFue ? 'Pedírselo otra vez' : 'Volver a avisar'}
              </Boton>
              <p class="pista">¿No le llega? En el móvil: PilotoPC › Más › «Compartir la pantalla con el PC». Hace falta la app 2.2 o más nueva.</p>
            </div>
          {:else if !hayImagen}
            <div class="capa"><LoaderCircle size={26} class="gira" /><p>{conectado ? 'Recibiendo la pantalla…' : 'Conectando…'}</p></div>
          {/if}
        </div>

        <nav class="navegacion" aria-label="Botones del móvil">
          <button onclick={() => boton('atras')} title="Atrás (clic derecho)" aria-label="Atrás"><Triangle size={17} style="rotate: -90deg" /></button>
          <button onclick={() => boton('inicio')} title="Inicio (clic de la rueda)" aria-label="Inicio"><Circle size={18} /></button>
          <button onclick={() => boton('recientes')} title="Apps recientes" aria-label="Apps recientes"><Square size={16} /></button>
        </nav>
      </div>
      <p class="pista-teclado" class:activa={enfocado && hayImagen}>
        {#if enfocado && hayImagen}Lo que escribas va al móvil · Esc = atrás · Ctrl+V pega lo copiado en el PC
        {:else}Haz clic en la pantalla del móvil para usar el teclado{/if}
      </p>
    </div>

    <aside class="lado" aria-label="Más botones del móvil">
      {#each LADO as l (l.b)}
        {@const Icono = l.icono}
        <button onclick={() => boton(l.b)} title={l.etiqueta}><Icono size={18} /><span>{l.etiqueta}</span></button>
      {/each}
    </aside>
  </div>
</div>

<Hoja bind:abierta={escribir} titulo="Escribir en el móvil" subtitulo="Se escribe en el campo de texto que esté tocado en el móvil." ancho={480}>
  <textarea class="escribir" bind:value={textoEscribir} rows="5" placeholder="Escribe o pega aquí…"
    onkeydown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) enviarEscrito(); }}></textarea>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (escribir = false)}>Cancelar</Boton>
    <Boton variante="primario" icono={Send} deshabilitado={!textoEscribir} onclick={enviarEscrito}>Escribir</Boton>
  {/snippet}
</Hoja>

<style>
  .ver { display: flex; flex-direction: column; height: 100%; background: #05060a; overflow: hidden; }
  .barra {
    display: flex; align-items: center; gap: 8px; flex-shrink: 0; min-height: 58px; padding: var(--seguro-arriba) 12px 0 8px;
    background: rgba(13, 15, 21, 0.88); border-bottom: 1px solid var(--borde);
  }
  .titulo { display: flex; flex-direction: column; min-width: 0; flex: 1; line-height: 1.25; }
  .nombre { display: flex; align-items: center; gap: 8px; font-weight: 620; font-size: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .sub { font-size: 12px; color: var(--texto-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-variant-numeric: tabular-nums; }
  .acciones { display: flex; align-items: center; gap: 4px; flex-shrink: 0; }
  .solo-ancho { margin-right: 6px; }
  .boton-barra {
    display: grid; place-items: center; width: 40px; height: 40px; border: 0; border-radius: 12px; background: none;
    color: var(--texto-2); transition: background var(--rapido), color var(--rapido);
  }
  .boton-barra:hover:not(:disabled) { background: var(--superficie-2); color: var(--texto); }
  .boton-barra:disabled { opacity: 0.4; }
  .boton-barra.rojo:hover { background: var(--error-suave); color: var(--error); }

  .banda {
    display: flex; align-items: center; gap: 10px; padding: 9px 16px; font-size: 13px; color: var(--texto);
    background: rgba(251, 191, 36, 0.1); border-bottom: 1px solid rgba(251, 191, 36, 0.2);
  }
  .banda :global(svg) { flex: none; color: var(--aviso); }
  .banda span { flex: 1; min-width: 0; }
  .banda button {
    flex: none; height: 30px; padding: 0 14px; border-radius: 99px; border: 1px solid rgba(251, 191, 36, 0.35);
    background: rgba(251, 191, 36, 0.14); color: var(--aviso); font: 600 12.5px var(--letra);
  }

  .cuerpo { flex: 1; min-height: 0; display: flex; }
  .escena { flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: stretch; padding: 18px 18px 8px; }
  .area {
    flex: 1; min-height: 0; position: relative; display: flex; flex-direction: column; align-items: center; justify-content: center;
    gap: 10px; outline: none; user-select: none; -webkit-user-select: none;
    padding: 12px 0 66px;          /* el marco del móvil y, abajo, sitio para sus botones */
  }
  .campo {
    position: absolute; left: 0; top: 0; width: 1px; height: 1px; padding: 0; border: 0; opacity: 0;
    resize: none; overflow: hidden; pointer-events: none; color: transparent; background: transparent;
  }
  .telefono {
    position: relative; flex: none; border-radius: 26px; padding: 0; background: #000; overflow: hidden;
    box-shadow: 0 0 0 9px #11141b, 0 0 0 10px rgba(255, 255, 255, 0.08), 0 40px 90px -30px rgba(0, 0, 0, 0.95);
    transition: box-shadow var(--rapido);
  }
  .area.enfocado .telefono.con-imagen {
    box-shadow: 0 0 0 9px #11141b, 0 0 0 10px rgba(34, 211, 238, 0.45), 0 40px 90px -30px rgba(0, 0, 0, 0.95);
  }
  canvas {
    display: block; width: 100%; height: 100%; touch-action: none; opacity: 0; cursor: pointer;
    transition: opacity 300ms ease, filter 300ms;
  }
  canvas.visible { opacity: 1; }
  canvas.atenuado { filter: saturate(0.4) brightness(0.55); }
  .marca {
    position: absolute; width: 34px; height: 34px; margin: -17px 0 0 -17px; border-radius: 50%; pointer-events: none;
    background: rgba(255, 255, 255, 0.32); box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.5);
    animation: toque 520ms ease-out both;
  }
  @keyframes toque { from { transform: scale(0.5); opacity: 1; } to { transform: scale(1.5); opacity: 0; } }
  .capa {
    position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px;
    padding: 24px; text-align: center; background: radial-gradient(120% 90% at 50% 30%, #101522 0%, #06080d 75%);
  }
  .capa strong { font-size: 16px; }
  .capa p { margin: 0; font-size: 13px; color: var(--texto-2); line-height: 1.45; }
  .capa .pista { margin-top: 6px; font-size: 12px; color: var(--texto-3); }
  .icono-capa { display: grid; place-items: center; width: 56px; height: 56px; border-radius: 18px; background: var(--acento-suave); color: var(--acento); animation: latido 2s ease-in-out infinite; }

  .navegacion {
    position: absolute; bottom: 4px; left: 50%; translate: -50% 0; display: flex; gap: 6px; padding: 5px;
    border-radius: 99px; background: var(--superficie); border: 1px solid var(--borde);
  }
  .navegacion button {
    display: grid; place-items: center; width: 58px; height: 36px; border: 0; border-radius: 99px; background: none; color: var(--texto-2);
  }
  .navegacion button:hover { background: var(--superficie-2); color: var(--texto); }
  .pista-teclado { margin: 6px 0 0; text-align: center; font-size: 12px; color: var(--texto-3); }
  .pista-teclado.activa { color: var(--acento); }

  .lado {
    flex: none; width: 210px; display: flex; flex-direction: column; gap: 4px; padding: 18px 12px; overflow-y: auto;
    border-left: 1px solid var(--borde); background: var(--fondo-2);
  }
  .lado button {
    display: flex; align-items: center; gap: 11px; height: 40px; padding: 0 12px; border: 0; border-radius: 11px;
    background: none; color: var(--texto-2); font: 520 13.5px var(--letra); text-align: left;
  }
  .lado button:hover { background: var(--superficie-2); color: var(--texto); }
  .lado button:active { transform: scale(0.98); }
  .lado :global(svg) { flex: none; color: var(--acento); }

  .escribir {
    width: 100%; resize: vertical; min-height: 120px; padding: 12px 14px; border-radius: var(--radio-s);
    border: 1px solid var(--borde-2); background: var(--superficie-2); color: var(--texto); font: 15px var(--letra);
  }

  @media (max-width: 980px) {
    .solo-ancho { display: none; }
  }
  @media (max-width: 760px) {
    .cuerpo { flex-direction: column; }
    .lado { width: auto; flex-direction: row; flex-wrap: nowrap; overflow-x: auto; border-left: 0; border-top: 1px solid var(--borde); padding: 8px; }
    .lado button span { display: none; }
    .lado button { flex: none; width: 44px; justify-content: center; padding: 0; }
  }
</style>
