// Archivos entre el PC y este dispositivo: descargas (enlace de un solo uso), vistas previas con la llave
// y subidas por trozos que se reanudan solas si la conexión se corta (el túnel, el 4G…).
import { borrar, conexion, ErrorApi, post } from './api';

export interface Enlace { url: string; nombre: string; tam: number }
export type OrigenDescarga = { ruta: string } | { envio: string } | { portapapeles: string; n: number };

interface PuenteDescargas { descargar?: (url: string, nombre: string) => void }

/** Pide al PC un enlace temporal y lo descarga con el gestor de descargas del navegador (o de la app). */
export async function descargar(origen: OrigenDescarga): Promise<Enlace> {
  const r = await post<Enlace>('/api/archivos/enlace', origen);
  const url = new URL(conexion.base + r.url, location.href).href;
  const puente = window.PilotoApp as PuenteDescargas | undefined;
  if (conexion.android && typeof puente?.descargar === 'function') {
    puente.descargar(url, r.nombre);
    return r;
  }
  const a = document.createElement('a');
  a.href = url;
  a.download = r.nombre;
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  a.remove();
  return r;
}

/** Enlace para ver (fotos, vídeos, PDF…) sin descargar: vale 10 minutos y no necesita la llave. */
export async function enlaceVer(ruta: string): Promise<string> {
  const r = await post<Enlace>('/api/archivos/enlace', { ruta, ver: true });
  return new URL(conexion.base + r.url, location.href).href;
}

// ---------------------------------------------------------------- imágenes con llave ----
const cache = new Map<string, Promise<string>>();
const cola: (() => void)[] = [];
let activas = 0;
const MAX_CACHE = 300;

function turno(): Promise<void> {
  if (activas < 4) {
    activas++;
    return Promise.resolve();
  }
  return new Promise((r) => cola.push(() => { activas++; r(); }));
}
function liberar() {
  activas--;
  cola.shift()?.();
}

/** Descarga una imagen protegida (miniaturas, portapapeles) y da una URL local para <img>. */
export function imagenConLlave(ruta: string): Promise<string> {
  const ya = cache.get(ruta);
  if (ya) return ya;
  const p = (async () => {
    await turno();
    try {
      const r = await fetch(conexion.base + ruta, {
        headers: conexion.token ? { Authorization: `Bearer ${conexion.token}` } : {}, cache: 'no-store',
      });
      if (!r.ok) throw new Error(String(r.status));
      return URL.createObjectURL(await r.blob());
    } finally {
      liberar();
    }
  })();
  p.catch(() => cache.delete(ruta));
  cache.set(ruta, p);
  if (cache.size > MAX_CACHE) {
    const [primera, vieja] = cache.entries().next().value as [string, Promise<string>];
    cache.delete(primera);
    vieja.then((u) => URL.revokeObjectURL(u)).catch(() => {});
  }
  return p;
}

export function miniatura(ruta: string, lado = 192): string {
  return `/api/archivos/miniatura?ruta=${encodeURIComponent(ruta)}&lado=${lado}`;
}

// --------------------------------------------------------------------- subidas ----
export interface Subida {
  id: number; nombre: string; tam: number; enviado: number; velocidad: number;
  estado: 'esperando' | 'subiendo' | 'reintentando' | 'hecho' | 'error' | 'cancelada';
  error?: string; destino: string; resultado?: { nombre: string; ruta?: string; envio?: unknown };
}

const REINTENTOS = 8;

class Subidas {
  lista = $state<Subida[]>([]);
  activas = $derived(this.lista.filter((s) => s.estado === 'esperando' || s.estado === 'subiendo' || s.estado === 'reintentando'));
  private sig = 0;
  private cancelar = new Map<number, () => void>();

  /** Sube archivos al PC uno detrás de otro. `carpeta` vacía = Recibidos; `enviarA` (solo el PC) = enviarlos al móvil. */
  async subir(archivos: File[], opciones: { carpeta?: string; enviarA?: string; destino?: string } = {},
    alTerminar?: (s: Subida) => void) {
    const nuevas = archivos.map((f) => ({
      archivo: f,
      s: { id: ++this.sig, nombre: f.name, tam: f.size, enviado: 0, velocidad: 0, estado: 'esperando', destino: opciones.destino ?? '' } as Subida,
    }));
    this.lista = [...this.lista.filter((x) => x.estado !== 'hecho' && x.estado !== 'cancelada'), ...nuevas.map((n) => n.s)];
    for (const { archivo, s } of nuevas) {
      const viva = this.buscar(s.id);
      if (!viva || viva.estado === 'cancelada') continue;
      await this.una(archivo, viva, opciones);
      alTerminar?.(viva);
    }
  }

  private buscar(id: number) {
    return this.lista.find((x) => x.id === id);
  }

  quitar(id: number) {
    this.cancelar.get(id)?.();
    const s = this.buscar(id);
    if (s && s.estado !== 'hecho') s.estado = 'cancelada';
    this.lista = this.lista.filter((x) => x.id !== id);
  }

  limpiar() {
    this.lista = this.lista.filter((x) => x.estado !== 'hecho' && x.estado !== 'error' && x.estado !== 'cancelada');
  }

  private async una(f: File, s: Subida, op: { carpeta?: string; enviarA?: string }) {
    let id = '';
    try {
      const r = await post<{ id: string; trozo: number; recibido: number }>('/api/archivos/subida', {
        nombre: f.name, tam: f.size, ...(op.carpeta ? { carpeta: op.carpeta } : {}), ...(op.enviarA ? { enviar_a: op.enviarA } : {}),
      });
      id = r.id;
      let cancelada = false;
      let xhr: XMLHttpRequest | null = null;
      this.cancelar.set(s.id, () => {
        cancelada = true;
        xhr?.abort();
        borrar(`/api/archivos/subida/${id}`).catch(() => {});
      });
      s.estado = 'subiendo';
      let desde = r.recibido;
      let fallos = 0;
      let t0 = performance.now();
      let b0 = desde;
      while (true) {
        if (cancelada) return;
        const fin = Math.min(f.size, desde + r.trozo);
        try {
          const res = await new Promise<{ estado: number; datos: any }>((ok, mal) => {
            const x = new XMLHttpRequest();
            xhr = x;
            x.open('PUT', `${conexion.base}/api/archivos/subida/${id}?desde=${desde}`);
            if (conexion.token) x.setRequestHeader('Authorization', `Bearer ${conexion.token}`);
            x.setRequestHeader('Content-Type', 'application/octet-stream');
            x.timeout = 120000;
            x.upload.onprogress = (e) => {
              s.enviado = desde + e.loaded;
              const dt = (performance.now() - t0) / 1000;
              if (dt > 0.7) {
                s.velocidad = (s.enviado - b0) / dt;
                t0 = performance.now();
                b0 = s.enviado;
              }
            };
            x.onload = () => {
              let d: any = null;
              try { d = JSON.parse(x.responseText); } catch { /* nada */ }
              ok({ estado: x.status, datos: d });
            };
            x.onerror = () => mal(new Error('red'));
            x.ontimeout = () => mal(new Error('red'));
            x.onabort = () => mal(new Error('cancelada'));
            x.send(f.slice(desde, fin));
          });
          if (res.estado === 409 && typeof res.datos?.recibido === 'number') {
            desde = res.datos.recibido;                  // el PC ya tenía más (o menos): seguir desde ahí
            continue;
          }
          if (res.estado < 200 || res.estado >= 300) {
            throw new ErrorApi(res.datos?.error || `Error ${res.estado}`, res.estado);
          }
          fallos = 0;
          s.estado = 'subiendo';
          desde = res.datos.recibido ?? fin;
          s.enviado = desde;
          if (res.datos.completo) {
            s.estado = 'hecho';
            s.resultado = res.datos;
            return;
          }
        } catch (e) {
          if (cancelada || (e as Error).message === 'cancelada') return;
          if (e instanceof ErrorApi && e.estado !== 0 && e.estado < 500) throw e;
          if (++fallos > REINTENTOS) throw new ErrorApi('Se cortó la conexión con el PC demasiadas veces.', 0);
          s.estado = 'reintentando';
          await new Promise((r) => setTimeout(r, Math.min(15000, 800 * 2 ** fallos)));
          // ¿por dónde iba de verdad?
          try {
            const est = await fetch(`${conexion.base}/api/archivos/subida/${id}`, {
              headers: conexion.token ? { Authorization: `Bearer ${conexion.token}` } : {}, cache: 'no-store',
            });
            if (est.status === 404) throw new ErrorApi('El PC perdió la subida (¿se reinició?). Vuelve a intentarlo.', 404);
            if (est.ok) desde = (await est.json()).recibido;
          } catch (e2) {
            if (e2 instanceof ErrorApi) throw e2;
          }
        }
      }
    } catch (e) {
      s.estado = 'error';
      s.error = (e as Error).message;
    } finally {
      this.cancelar.delete(s.id);
    }
  }
}

export const subidas = new Subidas();

// ------------------------------------------------------------------------ tipos ----
const TIPOS: [RegExp, string][] = [
  [/^\.(png|jpe?g|gif|webp|bmp|heic|avif|svg|ico|tiff?)$/, 'imagen'],
  [/^\.(mp4|mkv|mov|avi|webm|wmv|m4v|flv)$/, 'video'],
  [/^\.(mp3|wav|flac|ogg|m4a|aac|wma|opus)$/, 'audio'],
  [/^\.(zip|rar|7z|tar|gz|bz2|xz|iso)$/, 'comprimido'],
  [/^\.(pdf)$/, 'pdf'],
  [/^\.(docx?|odt|rtf|txt|md|pages)$/, 'texto'],
  [/^\.(xlsx?|ods|csv|numbers)$/, 'tabla'],
  [/^\.(pptx?|odp|key)$/, 'presentacion'],
  [/^\.(exe|msi|bat|cmd|ps1|lnk|appx|msix)$/, 'programa'],
  [/^\.(py|js|ts|json|html?|css|java|cs|cpp|c|h|rs|go|sh|ya?ml|xml|ini|toml)$/, 'codigo'],
];

export function tipoDe(ext: string): string {
  for (const [re, t] of TIPOS) if (re.test(ext)) return t;
  return 'otro';
}

/** Lo que el navegador sabe enseñar sin descargarlo. */
export function seVe(ext: string): boolean {
  return /^\.(png|jpe?g|gif|webp|bmp|avif|svg|mp4|webm|mp3|wav|ogg|m4a|opus|pdf|txt)$/.test(ext);
}
