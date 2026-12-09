// Dónde está el PC y con qué llave le hablamos.
//
//  · Ventana del PC: abre «/?local=TOKEN» (token aleatorio en cada arranque). Se guarda solo en esta pestaña.
//  · App Android: el puente nativo «PilotoApp» da la dirección del PC y el token del móvil.
//  · Navegador de otro PC: se vincula con un código y guarda su token (y pide el PIN en cada sesión).

export type TipoConexion = 'local' | 'dispositivo' | 'ninguno';

interface PuenteAndroid {
  config?: () => string;
  escanear?: (id: string) => void;
  [k: string]: unknown;
}

declare global {
  interface Window {
    PilotoApp?: PuenteAndroid;
  }
}

const CLAVE_TOKEN = 'pilotopc.token';
const CLAVE_LOCAL = 'pilotopc.local';
const CLAVE_LANZADOR = 'pilotopc.lanzador';

export const conexion = {
  base: '',
  token: '',
  tipo: 'ninguno' as TipoConexion,
  android: false,
  /** Código de vinculación que trae el enlace (lanzador o «Vincular un navegador»): se canjea solo. */
  codigoPendiente: '',
  /** Se entró desde el lanzador web: al salir, volver a él. */
  lanzador: '',
};

/** Lo que trae el «#» del enlace: «#acceso=LLAVE[&sesion=1][&lanzador=URL]» o «#vincular=CÓDIGO».
 *  Va en el fragmento (nunca llega a ningún servidor) y se borra de la barra de direcciones al leerlo. */
function leerFragmento(): { acceso?: string; sesion?: boolean; vincular?: string; lanzador?: string } | null {
  const h = location.hash;
  if (!/^#(acceso|vincular)=/.test(h)) return null;
  const p = new URLSearchParams(h.slice(1));
  history.replaceState(null, '', location.pathname + location.search + '#/');
  const lanzador = p.get('lanzador') ?? '';
  return {
    acceso: p.get('acceso') || undefined,
    sesion: p.get('sesion') === '1',
    vincular: p.get('vincular') || undefined,
    lanzador: /^https?:\/\//.test(lanzador) ? lanzador : undefined,
  };
}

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
  const frag = leerFragmento();
  if (frag?.lanzador) {
    conexion.lanzador = frag.lanzador;
    try {
      sessionStorage.setItem(CLAVE_LANZADOR, frag.lanzador);
    } catch {
      /* nada */
    }
  } else {
    try {
      conexion.lanzador = sessionStorage.getItem(CLAVE_LANZADOR) ?? '';
    } catch {
      /* nada */
    }
  }
  if (frag?.acceso) guardarToken(frag.acceso, !frag.sesion);
  if (frag?.vincular) conexion.codigoPendiente = frag.vincular;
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
    t = sessionStorage.getItem(CLAVE_TOKEN) || localStorage.getItem(CLAVE_TOKEN);
  } catch {
    /* nada */
  }
  conexion.token = t || '';
  conexion.tipo = t ? 'dispositivo' : 'ninguno';
}

/** `recordar` = false: solo para esta pestaña (ordenador compartido). */
export function guardarToken(token: string, recordar = true) {
  conexion.token = token;
  conexion.tipo = 'dispositivo';
  try {
    if (recordar) {
      localStorage.setItem(CLAVE_TOKEN, token);
      sessionStorage.removeItem(CLAVE_TOKEN);
    } else {
      sessionStorage.setItem(CLAVE_TOKEN, token);
      localStorage.removeItem(CLAVE_TOKEN);
    }
  } catch {
    /* nada */
  }
}

export function olvidarToken() {
  conexion.token = '';
  conexion.tipo = 'ninguno';
  try {
    localStorage.removeItem(CLAVE_TOKEN);
    sessionStorage.removeItem(CLAVE_TOKEN);
  } catch {
    /* nada */
  }
  if (conexion.android) (window.PilotoApp?.olvidarEste as (() => void) | undefined)?.();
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
    // La pasarela de la app Android no llega al PC (está buscando otro camino): es un corte, no un error del PC.
    if (conexion.android && (r.status === 502 || r.status === 503) && (datos?.codigo === 'sin_conexion' || datos?.codigo === 'sin_pc')) {
      throw new ErrorApi('No hay conexión con el PC.', 0, 'red');
    }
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
