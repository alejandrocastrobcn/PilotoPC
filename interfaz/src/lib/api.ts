// Dónde está el PC y con qué llave le hablamos.
//
//  · Ventana del PC: abre «/?local=TOKEN» (token aleatorio en cada arranque). Se guarda solo en esta pestaña.
//  · App Android: el puente nativo «PilotoApp» da la dirección del PC y el token del móvil.
//  · Navegador de otro PC: se vincula con un código y guarda su token (y pide el PIN en cada sesión).

export type TipoConexion = 'local' | 'dispositivo' | 'ninguno';

interface PuenteAndroid {
  config?: () => string;
  olvidar?: () => void;
  [k: string]: unknown;
}

declare global {
  interface Window {
    PilotoApp?: PuenteAndroid;
  }
}

const CLAVE_TOKEN = 'pilotopc.token';
const CLAVE_LOCAL = 'pilotopc.local';

export const conexion = {
  base: '',
  token: '',
  tipo: 'ninguno' as TipoConexion,
  android: false,
};

function leerAndroid(): { base: string; token: string } | null {
  try {
    const crudo = window.PilotoApp?.config?.();
    if (!crudo) return null;
    const d = JSON.parse(crudo);
    if (d && typeof d.base === 'string' && typeof d.token === 'string' && d.token) return d;
  } catch {
    /* sin puente */
  }
  return null;
}

export function iniciarConexion() {
  const url = new URL(location.href);
  const local = url.searchParams.get('local');
  if (local) {
    try {
      sessionStorage.setItem(CLAVE_LOCAL, local);
    } catch {
      /* almacenamiento bloqueado */
    }
    url.searchParams.delete('local');
    history.replaceState(null, '', url.pathname + url.search + url.hash);
  }
  const android = leerAndroid();
  if (android) {
    conexion.base = android.base.replace(/\/+$/, '');
    conexion.token = android.token;
    conexion.tipo = 'dispositivo';
    conexion.android = true;
    return;
  }
  let guardado: string | null = null;
  try {
    guardado = local || sessionStorage.getItem(CLAVE_LOCAL);
  } catch {
    guardado = local;
  }
  if (guardado) {
    conexion.token = guardado;
    conexion.tipo = 'local';
    return;
  }
  let t: string | null = null;
  try {
    t = localStorage.getItem(CLAVE_TOKEN);
  } catch {
    /* nada */
  }
  conexion.token = t || '';
  conexion.tipo = t ? 'dispositivo' : 'ninguno';
}

export function guardarToken(token: string) {
  conexion.token = token;
  conexion.tipo = 'dispositivo';
  try {
    localStorage.setItem(CLAVE_TOKEN, token);
  } catch {
    /* nada */
  }
}

export function olvidarToken() {
  conexion.token = '';
  conexion.tipo = 'ninguno';
  try {
    localStorage.removeItem(CLAVE_TOKEN);
  } catch {
    /* nada */
  }
  if (conexion.android) window.PilotoApp?.olvidar?.();
}

export class ErrorApi extends Error {
  constructor(
    mensaje: string,
    public estado: number,
    public codigo?: string,
    public datos?: Record<string, unknown>,
  ) {
    super(mensaje);
  }
}

type Oyente = (e: ErrorApi) => void;
const oyentesAuth: Oyente[] = [];
export function alFallarAuth(f: Oyente) {
  oyentesAuth.push(f);
}

export async function api<T = any>(metodo: string, ruta: string, cuerpo?: unknown, espera = 25000): Promise<T> {
  let r: Response;
  try {
    r = await fetch(conexion.base + ruta, {
      method: metodo,
      headers: {
        ...(conexion.token ? { Authorization: `Bearer ${conexion.token}` } : {}),
        ...(cuerpo !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      body: cuerpo !== undefined ? JSON.stringify(cuerpo) : undefined,
      signal: AbortSignal.timeout(espera),
      cache: 'no-store',
    });
  } catch (e) {
    const nombre = (e as Error)?.name;
    throw new ErrorApi(nombre === 'TimeoutError' ? 'El PC tarda demasiado en responder.' : 'No hay conexión con el PC.', 0, 'red');
  }
  let datos: any = null;
  try {
    datos = await r.json();
  } catch {
    /* sin cuerpo JSON */
  }
  if (!r.ok) {
    const e = new ErrorApi(datos?.error || `Error ${r.status}`, r.status, datos?.codigo, datos);
    if (r.status === 401 || (r.status === 403 && datos?.codigo === 'remoto_off')) {
      for (const f of oyentesAuth) f(e);
    }
    throw e;
  }
  return datos as T;
}

export const get = <T = any>(ruta: string) => api<T>('GET', ruta);
export const post = <T = any>(ruta: string, cuerpo: unknown = {}) => api<T>('POST', ruta, cuerpo);
export const patch = <T = any>(ruta: string, cuerpo: unknown) => api<T>('PATCH', ruta, cuerpo);
export const put = <T = any>(ruta: string, cuerpo: unknown) => api<T>('PUT', ruta, cuerpo);
export const borrar = <T = any>(ruta: string) => api<T>('DELETE', ruta);

export function urlWs(ruta = '/ws'): string {
  if (conexion.base) return conexion.base.replace(/^http/, 'ws') + ruta;
  return (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + ruta;
}

export function urlRecurso(ruta: string): string {
  return conexion.base + ruta;
}
