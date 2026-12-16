// Visor de la pantalla del PC: WebSocket /ws/pantalla → descodificar → pintar en un <canvas>.
//
//  · Vídeo H.264 / VP8 con WebCodecs (solo en contexto seguro: https o la app) o, si no, imágenes JPEG.
//  · Cada imagen pintada se confirma al PC («ack»): así el PC nunca manda más de lo que este
//    aparato puede mostrar y la imagen va siempre al día, aunque la conexión sea lenta.
//  · Si se corta la conexión, vuelve a conectar solo.
import { conexion, urlWs } from '../api';

export type Codec = 'h264' | 'vp8' | 'jpeg';
export type Calidad = 'auto' | 'alta' | 'media' | 'baja' | 'minima';
export interface Monitor { n: number; x: number; y: number; ancho: number; alto: number; principal: boolean }
export interface Hola { monitores: Monitor[]; monitor: number; control: boolean; calidad: Calidad; fps: number }
export interface InfoVideo {
  codec: string; tipo: Codec; ancho: number; alto: number; monitor: number; mon_ancho: number; mon_alto: number;
  nivel: string; calidad: Calidad; motor: string;
}
export interface Stats { fps: number; kbps: number; rtt: number; nivel: string; atasco: number; pintados: number }
export interface CursorRemoto { x: number; y: number; v: boolean; f: string }
export type EstadoVisor = 'conectando' | 'viendo' | 'reconectando' | 'cerrado';
export interface Cierre { codigo: number; titulo: string; texto: string; reintentar: boolean }

export interface Oyentes {
  estado?: (e: EstadoVisor, cierre?: Cierre) => void;
  hola?: (h: Hola) => void;
  video?: (v: InfoVideo) => void;
  cursor?: (c: CursorRemoto) => void;
  stats?: (s: Stats) => void;
  aviso?: (texto: string) => void;
  primeraImagen?: () => void;
  grabacion?: (g: { estado: 'grabando' | 'lista' | 'error'; id?: string; pasos?: number; segundos?: number; error?: string; lleno?: boolean }) => void;
  /** Cualquier otro mensaje del otro lado (p. ej. «movil» o «foco» en el espejo del móvil). */
  otro?: (o: any) => void;
}

export interface Opciones {
  /** Dónde conectar (por defecto la pantalla del PC). */
  ruta?: string;
  /** Textos propios para los cierres (tienen prioridad sobre los de la pantalla del PC). */
  cierres?: Record<number, Omit<Cierre, 'codigo'>>;
}

type Imagen = { img: VideoFrame | ImageBitmap; n: number };

const CIERRES: Record<number, Omit<Cierre, 'codigo'>> = {
  4401: { titulo: 'Sesión caducada', texto: 'Este dispositivo ya no tiene permiso. Vuelve a vincularlo desde el PC.', reintentar: false },
  4403: { titulo: 'El PC no deja ver su pantalla', texto: 'Actívalo en el PC: Ajustes › Acceso remoto › «Dejar ver la pantalla».', reintentar: false },
  4409: { titulo: 'El PC ha cortado la conexión', texto: 'Alguien en el PC ha pulsado «Cortar». Puedes volver a conectar cuando quieras.', reintentar: false },
  4429: { titulo: 'Demasiadas pantallas abiertas', texto: 'Ya hay 4 dispositivos viendo este PC. Cierra alguno e inténtalo otra vez.', reintentar: false },
  4500: { titulo: 'No puedo ver la pantalla del PC', texto: 'Puede que el PC esté bloqueado o con la pantalla apagada. Desbloquéalo e inténtalo otra vez.', reintentar: false },
};

/** Qué formatos de vídeo sabe mostrar este navegador (por orden de preferencia). */
export async function codecsDisponibles(): Promise<Codec[]> {
  const res: Codec[] = [];
  if (typeof VideoDecoder !== 'undefined' && typeof EncodedVideoChunk !== 'undefined') {
    const prueba = async (codec: string) => {
      try {
        return (await VideoDecoder.isConfigSupported({ codec, optimizeForLatency: true })).supported === true;
      } catch {
        return false;
      }
    };
    if (await prueba('avc1.42E01F')) res.push('h264');
    if (await prueba('vp8')) res.push('vp8');
  }
  res.push('jpeg');
  return res;
}

export class Visor {
  private ws: WebSocket | null = null;
  private ctx: CanvasRenderingContext2D;
  private decoder: VideoDecoder | null = null;
  private info: InfoVideo | null = null;
  private esperandoClave = true;
  private sinAck: number[] = [];               // imágenes recibidas y aún sin pintar
  private pendiente: Imagen | null = null;     // la última descodificada, esperando al siguiente refresco
  private rafPedido = false;
  private colaJpeg: Promise<void> = Promise.resolve();
  private ultimaClave = 0;
  private fallos: Record<string, number> = {};
  private reintento = 0;
  private temporizador: ReturnType<typeof setTimeout> | null = null;
  private pintados = 0;
  private hayImagen = false;
  private cerrado = false;
  private ultimoMover = 0;
  private moverPendiente: { x: number; y: number } | null = null;
  private temporizadorMover: ReturnType<typeof setTimeout> | null = null;

  codecs: Codec[] = ['jpeg'];
  calidad: Calidad = 'auto';
  fps = 30;
  monitor = 0;
  control = false;
  estado: EstadoVisor = 'conectando';

  constructor(private canvas: HTMLCanvasElement, private on: Oyentes = {}, private opc: Opciones = {}) {
    const ctx = canvas.getContext('2d', { alpha: false, desynchronized: true });
    if (!ctx) throw new Error('Este navegador no puede pintar la pantalla.');
    this.ctx = ctx;
    document.addEventListener('visibilitychange', this.alCambiarVisibilidad);
  }

  // ---------------------------------------------------------------- conexión ----
  conectar() {
    this.cerrado = false;
    if (this.temporizador) clearTimeout(this.temporizador);
    this.cerrarWs();
    this.ponerEstado(this.hayImagen ? 'reconectando' : 'conectando');
    let ws: WebSocket;
    try {
      ws = new WebSocket(urlWs(this.opc.ruta ?? '/ws/pantalla'));
    } catch {
      this.reconectar();
      return;
    }
    ws.binaryType = 'arraybuffer';
    this.ws = ws;
    ws.onopen = () => {
      ws.send(JSON.stringify({ t: 'auth', token: conexion.token }));
      this.enviarConfig();
      if (document.hidden) this.enviar({ t: 'pausa', si: true });
    };
    ws.onmessage = (m) => {
      if (typeof m.data === 'string') {
        try {
          this.alMensaje(JSON.parse(m.data));
        } catch (e) {
          console.error(e);
        }
      } else {
        this.alBinario(m.data as ArrayBuffer);
      }
    };
    ws.onclose = (ev) => {
      if (this.ws !== ws) return;
      this.ws = null;
      this.reiniciarDescodificador();
      if (this.cerrado) return;
      const c = this.opc.cierres?.[ev.code] ?? CIERRES[ev.code];
      if (c && !c.reintentar) {
        this.ponerEstado('cerrado', { codigo: ev.code, ...c });
        return;
      }
      this.reconectar();
    };
  }

  private reconectar() {
    if (this.cerrado) return;
    this.ponerEstado(this.hayImagen ? 'reconectando' : 'conectando');
    const espera = Math.min(8000, 500 * 2 ** Math.min(this.reintento++, 4));
    this.temporizador = setTimeout(() => this.conectar(), espera);
  }

  private cerrarWs() {
    const ws = this.ws;
    this.ws = null;
    if (ws) {
      ws.onclose = null;
      ws.onmessage = null;
      try {
        ws.close();
      } catch {
        /* nada */
      }
    }
  }

  cerrar() {
    this.cerrado = true;
    if (this.temporizador) clearTimeout(this.temporizador);
    if (this.temporizadorMover) clearTimeout(this.temporizadorMover);
    document.removeEventListener('visibilitychange', this.alCambiarVisibilidad);
    this.cerrarWs();
    this.reiniciarDescodificador();
  }

  private ponerEstado(e: EstadoVisor, c?: Cierre) {
    this.estado = e;
    this.on.estado?.(e, c);
  }

  private alCambiarVisibilidad = () => {
    this.enviar({ t: 'pausa', si: document.hidden });
    if (document.hidden) this.soltarPendiente();
  };

  // ------------------------------------------------------------------ enviar ----
  enviar(o: Record<string, unknown>) {
    const ws = this.ws;
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(o));
  }

  /** Ratón/teclado hacia el PC (no hace nada si el PC no deja manejarlo). */
  entrada(o: Record<string, unknown>) {
    if (!this.control) return;
    if (o.t !== 'mover') this.soltarMover();
    this.enviar(o);
  }

  /** Mover el ratón a (x, y) entre 0 y 1: como mucho uno cada ~16 ms; siempre llega el último. */
  mover(x: number, y: number) {
    if (!this.control) return;
    this.moverPendiente = { x: Math.min(1, Math.max(0, x)), y: Math.min(1, Math.max(0, y)) };
    const ahora = performance.now();
    if (ahora - this.ultimoMover >= 16) {
      this.soltarMover();
    } else if (!this.temporizadorMover) {
      this.temporizadorMover = setTimeout(() => this.soltarMover(), 16 - (ahora - this.ultimoMover));
    }
  }

  private soltarMover() {
    if (this.temporizadorMover) {
      clearTimeout(this.temporizadorMover);
      this.temporizadorMover = null;
    }
    const m = this.moverPendiente;
    if (!m) return;
    this.moverPendiente = null;
    this.ultimoMover = performance.now();
    this.enviar({ t: 'mover', x: round5(m.x), y: round5(m.y) });
  }

  enviarConfig() {
    const o: Record<string, unknown> = { t: 'config', codecs: this.codecs, calidad: this.calidad, fps: this.fps };
    if (this.monitor) o.monitor = this.monitor;
    this.enviar(o);
  }

  configurar(c: { calidad?: Calidad; fps?: number; monitor?: number; codecs?: Codec[] }) {
    if (c.calidad) this.calidad = c.calidad;
    if (c.fps) this.fps = c.fps;
    if (c.monitor) this.monitor = c.monitor;
    if (c.codecs) this.codecs = c.codecs;
    this.enviarConfig();
  }

  /** Pedir una imagen completa ya (tras un error, o si se ve borroso). */
  pedirClave() {
    const ahora = performance.now();
    if (ahora - this.ultimaClave < 400) return;
    this.ultimaClave = ahora;
    this.enviar({ t: 'clave' });
  }

  // ---------------------------------------------------------------- recibir ----
  private alMensaje(o: any) {
    switch (o.t) {
      case 'hola':
        this.reintento = 0;
        this.control = !!o.control;
        if (!this.monitor) this.monitor = o.monitor;
        this.on.hola?.(o as Hola);
        break;
      case 'video':
        this.prepararVideo(o as InfoVideo);
        break;
      case 'cursor':
        this.on.cursor?.(o as CursorRemoto);
        break;
      case 'stats': {
        const p = this.pintados;
        this.pintados = 0;
        this.on.stats?.({ ...(o as Stats), pintados: p });
        break;
      }
      case 'aviso':
      case 'error':
        this.on.aviso?.(o.texto);
        break;
      case 'grabacion':
        this.on.grabacion?.(o);
        break;
      default:
        this.on.otro?.(o);
    }
  }

  private prepararVideo(v: InfoVideo) {
    this.reiniciarDescodificador();
    this.info = v;
    this.monitor = v.monitor;
    if (this.canvas.width !== v.ancho || this.canvas.height !== v.alto) {
      this.canvas.width = v.ancho;
      this.canvas.height = v.alto;
      this.ctx = this.canvas.getContext('2d', { alpha: false, desynchronized: true }) ?? this.ctx;
      this.ctx.imageSmoothingQuality = 'high';
    }
    this.on.video?.(v);
    if (v.tipo === 'jpeg') return;
    const config: VideoDecoderConfig = { codec: v.codec, optimizeForLatency: true };
    VideoDecoder.isConfigSupported(config).then(
      (r) => {
        if (this.info !== v) return;
        if (!r.supported) return this.descartarCodec(v.tipo);
        try {
          const d = new VideoDecoder({ output: (f) => this.alDescodificar(f), error: (e) => this.alFallar(e) });
          d.configure(config);
          this.decoder = d;
          this.esperandoClave = true;
          this.pedirClave();
        } catch {
          this.descartarCodec(v.tipo);
        }
      },
      () => this.descartarCodec(v.tipo),
    );
  }

  /** Este navegador no sabe mostrar ese formato: pasar al siguiente de la lista. */
  private descartarCodec(c: Codec) {
    if (c === 'jpeg') return;
    this.codecs = this.codecs.filter((x) => x !== c);
    if (!this.codecs.includes('jpeg')) this.codecs.push('jpeg');
    this.enviarConfig();
  }

  private alBinario(buf: ArrayBuffer) {
    if (buf.byteLength < 9) return;
    const dv = new DataView(buf);
    const tipo = dv.getUint8(0);
    const n = dv.getUint32(1);
    const datos = new Uint8Array(buf, 9);
    this.sinAck.push(n);
    if (tipo === 3) {
      this.jpeg(n, datos);
      return;
    }
    const d = this.decoder;
    const clave = tipo === 1;
    if (!d || d.state !== 'configured' || (this.esperandoClave && !clave)) {
      this.confirmarHasta(n);
      if (d) this.pedirClave();
      return;
    }
    this.esperandoClave = false;
    try {
      d.decode(new EncodedVideoChunk({ type: clave ? 'key' : 'delta', timestamp: n, data: datos }));
    } catch (e) {
      this.confirmarHasta(n);
      this.alFallar(e as Error);
    }
  }

  private jpeg(n: number, datos: Uint8Array) {
    const blob = new Blob([datos as BlobPart], { type: 'image/jpeg' });
    this.colaJpeg = this.colaJpeg.then(async () => {
      try {
        this.alDescodificar(await createImageBitmap(blob), n);
      } catch {
        this.confirmarHasta(n);
      }
    });
  }

  private alDescodificar(img: VideoFrame | ImageBitmap, n?: number) {
    const num = n ?? (img as VideoFrame).timestamp;
    if (this.pendiente) {
      this.pendiente.img.close();             // llega otra antes del refresco: se salta la vieja
    }
    this.pendiente = { img, n: num };
    if (document.hidden) {
      this.soltarPendiente();
      return;
    }
    if (!this.rafPedido) {
      this.rafPedido = true;
      requestAnimationFrame(this.pintar);
    }
  }

  private pintar = () => {
    this.rafPedido = false;
    const p = this.pendiente;
    if (!p) return;
    this.pendiente = null;
    try {
      this.ctx.drawImage(p.img, 0, 0, this.canvas.width, this.canvas.height);
    } finally {
      p.img.close();
    }
    this.pintados++;
    this.confirmarHasta(p.n);
    if (!this.hayImagen) {
      this.hayImagen = true;
      this.on.primeraImagen?.();
    }
    if (this.estado !== 'viendo') this.ponerEstado('viendo');
  };

  private soltarPendiente() {
    if (this.pendiente) {
      this.pendiente.img.close();
      this.confirmarHasta(this.pendiente.n);
      this.pendiente = null;
    }
  }

  /** Confirma al PC la imagen n y las anteriores (las que se saltaron también cuentan). */
  private confirmarHasta(n: number) {
    let i = 0;
    while (i < this.sinAck.length && this.sinAck[i] !== n) i++;
    if (i === this.sinAck.length) return;
    for (const x of this.sinAck.splice(0, i + 1)) this.enviar({ t: 'ack', n: x });
  }

  private confirmarTodo() {
    for (const x of this.sinAck.splice(0)) this.enviar({ t: 'ack', n: x });
  }

  private alFallar(e: unknown) {
    console.warn('Descodificador de vídeo:', e);
    const v = this.info;
    this.reiniciarDescodificador();
    if (!v) return;
    this.fallos[v.tipo] = (this.fallos[v.tipo] ?? 0) + 1;
    if (this.fallos[v.tipo] >= 3) {
      this.descartarCodec(v.tipo);           // falla una y otra vez: mejor otro formato
      return;
    }
    this.prepararVideo(v);
  }

  private reiniciarDescodificador() {
    if (this.decoder) {
      try {
        if (this.decoder.state !== 'closed') this.decoder.close();
      } catch {
        /* nada */
      }
      this.decoder = null;
    }
    if (this.pendiente) {
      this.pendiente.img.close();
      this.pendiente = null;
    }
    this.confirmarTodo();
    this.esperandoClave = true;
  }

  /** El otro lado se ha ido (y volverá con su propia cuenta de imágenes): olvidar lo pendiente sin confirmarlo. */
  olvidar() {
    this.sinAck = [];
    this.reiniciarDescodificador();
    this.info = null;
    this.hayImagen = false;               // al volver, la primera imagen se avisa otra vez
    if (this.ws) this.ponerEstado('conectando');
  }

  /** Imagen actual como PNG (para «Captura»). */
  captura(): Promise<Blob | null> {
    return new Promise((r) => this.canvas.toBlob((b) => r(b), 'image/png'));
  }

  get video(): InfoVideo | null {
    return this.info;
  }
}

function round5(v: number) {
  return Math.round(v * 100000) / 100000;
}
