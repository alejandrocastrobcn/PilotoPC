// Altavoz: el sonido del PC en este aparato (WebSocket /ws/sonido).
//
//  · Opus (48 kHz estéreo, ~100 kbit/s) con WebCodecs si el navegador puede; si no (página sin https),
//    PCM 24 kHz mono, que gasta más pero suena en cualquier sitio.
//  · Un pequeño colchón (~120 ms) evita cortes; si se acumula retraso, se salta trozos para ir al día.
import { conexion, urlWs } from '../api';

export type EstadoAltavoz = 'apagado' | 'conectando' | 'sonando' | 'error';

const COLCHON = 0.12;          // segundos de margen al empezar o tras un corte
const MAX_RETRASO = 0.45;      // más que esto acumulado: se descarta para no ir con retraso

export class Altavoz {
  private ctx: AudioContext | null = null;
  private volumen: GainNode | null = null;
  private ws: WebSocket | null = null;
  private decoder: AudioDecoder | null = null;
  private siguiente = 0;
  private ts = 0;
  private activo = false;
  private reintento = 0;
  private temporizador: ReturnType<typeof setTimeout> | null = null;
  formato: 'opus' | 'pcm' = 'pcm';
  estado: EstadoAltavoz = 'apagado';

  constructor(private alCambiar: (e: EstadoAltavoz, texto?: string) => void = () => {}) {}

  /** Llamar desde un toque del usuario (los navegadores solo dejan sonar así). */
  async encender() {
    if (this.activo) return;
    this.activo = true;
    this.reintento = 0;
    if (!this.ctx) {
      const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      this.ctx = new AC({ latencyHint: 'interactive' });
      this.volumen = this.ctx.createGain();
      this.volumen.connect(this.ctx.destination);
    }
    await this.ctx.resume().catch(() => {});
    this.formato = (await this.puedeOpus()) ? 'opus' : 'pcm';
    this.conectar();
  }

  apagar() {
    this.activo = false;
    if (this.temporizador) clearTimeout(this.temporizador);
    this.cerrarWs();
    this.cerrarDecoder();
    this.ctx?.suspend().catch(() => {});
    this.poner('apagado');
  }

  destruir() {
    this.apagar();
    this.ctx?.close().catch(() => {});
    this.ctx = null;
  }

  private poner(e: EstadoAltavoz, texto?: string) {
    this.estado = e;
    this.alCambiar(e, texto);
  }

  private async puedeOpus(): Promise<boolean> {
    if (typeof AudioDecoder === 'undefined' || typeof EncodedAudioChunk === 'undefined') return false;
    try {
      return (await AudioDecoder.isConfigSupported({ codec: 'opus', sampleRate: 48000, numberOfChannels: 2 })).supported === true;
    } catch {
      return false;
    }
  }

  private conectar() {
    this.cerrarWs();
    this.poner('conectando');
    let ws: WebSocket;
    try {
      ws = new WebSocket(urlWs('/ws/sonido'));
    } catch {
      this.reconectar();
      return;
    }
    ws.binaryType = 'arraybuffer';
    this.ws = ws;
    ws.onopen = () => {
      ws.send(JSON.stringify({ t: 'auth', token: conexion.token }));
      ws.send(JSON.stringify({ formato: this.formato }));
    };
    ws.onmessage = (m) => {
      if (typeof m.data === 'string') {
        try {
          const o = JSON.parse(m.data);
          if (o.t === 'hola') {
            this.reintento = 0;
            this.siguiente = 0;
            if (this.formato === 'opus') this.prepararOpus();
            this.poner('sonando');
          } else if (o.t === 'error') {
            this.poner('error', o.texto || 'El PC no puede enviar el sonido.');
          }
        } catch {
          /* nada */
        }
        return;
      }
      const b = new Uint8Array(m.data as ArrayBuffer);
      if (b[0] === 5) this.opus(b.subarray(1));
      else if (b[0] === 6) this.pcm(b.subarray(1));
    };
    ws.onclose = (ev) => {
      if (this.ws !== ws) return;
      this.ws = null;
      this.cerrarDecoder();
      if (!this.activo) return;
      if (ev.code === 4403) {
        this.activo = false;
        this.poner('error', ev.reason === 'sonido desactivado'
          ? 'El sonido está desactivado en el PC (Ajustes › Pantalla remota).'
          : 'El PC no deja ver ni oír su pantalla.');
        return;
      }
      if (ev.code === 4401 || ev.code === 4409) {
        this.activo = false;
        this.poner('apagado');
        return;
      }
      this.reconectar();
    };
  }

  private reconectar() {
    if (!this.activo) return;
    this.poner('conectando');
    const espera = Math.min(8000, 700 * 2 ** Math.min(this.reintento++, 4));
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

  // ------------------------------------------------------------------- Opus ----
  private prepararOpus() {
    this.cerrarDecoder();
    try {
      const d = new AudioDecoder({
        output: (a) => this.alDescodificar(a),
        error: () => {
          this.cerrarDecoder();
          this.prepararOpus();
        },
      });
      d.configure({ codec: 'opus', sampleRate: 48000, numberOfChannels: 2 });
      this.decoder = d;
      this.ts = 0;
    } catch {
      this.decoder = null;
    }
  }

  private cerrarDecoder() {
    if (this.decoder) {
      try {
        if (this.decoder.state !== 'closed') this.decoder.close();
      } catch {
        /* nada */
      }
      this.decoder = null;
    }
  }

  private opus(datos: Uint8Array) {
    const d = this.decoder;
    if (!d || d.state !== 'configured') return;
    try {
      d.decode(new EncodedAudioChunk({ type: 'key', timestamp: this.ts, data: datos }));
      this.ts += 20000;
    } catch {
      /* paquete roto: se salta */
    }
  }

  private alDescodificar(a: AudioData) {
    const ctx = this.ctx;
    try {
      if (!ctx) return;
      const canales = a.numberOfChannels;
      const buf = ctx.createBuffer(canales, a.numberOfFrames, a.sampleRate);
      try {
        for (let c = 0; c < canales; c++) {
          a.copyTo(buf.getChannelData(c), { planeIndex: c, format: 'f32-planar' });
        }
      } catch {
        // navegadores que no convierten: copiar tal cual y repartir
        const tmp = new Float32Array(a.numberOfFrames * canales);
        a.copyTo(tmp, { planeIndex: 0 });
        for (let c = 0; c < canales; c++) {
          const ch = buf.getChannelData(c);
          for (let i = 0; i < a.numberOfFrames; i++) ch[i] = tmp[i * canales + c];
        }
      }
      this.tocar(buf);
    } finally {
      a.close();
    }
  }

  // -------------------------------------------------------------------- PCM ----
  private pcm(datos: Uint8Array) {
    const ctx = this.ctx;
    if (!ctx || datos.byteLength < 2) return;
    const n = datos.byteLength >> 1;
    const dv = new DataView(datos.buffer, datos.byteOffset, n * 2);
    const buf = ctx.createBuffer(1, n, 24000);
    const ch = buf.getChannelData(0);
    for (let i = 0; i < n; i++) ch[i] = dv.getInt16(i * 2, true) / 32768;
    this.tocar(buf);
  }

  // ------------------------------------------------------------- reproducir ----
  private tocar(buf: AudioBuffer) {
    const ctx = this.ctx;
    if (!ctx || !this.volumen) return;
    const ahora = ctx.currentTime;
    if (this.siguiente < ahora + 0.01) {
      this.siguiente = ahora + COLCHON;      // empezar o se ha vaciado el colchón
    } else if (this.siguiente - ahora > MAX_RETRASO) {
      return;                                // vamos con retraso: saltar este trozo
    }
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(this.volumen);
    src.start(this.siguiente);
    this.siguiente += buf.duration;
  }
}
