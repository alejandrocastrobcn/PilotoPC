// El lanzador de la app Android habla con la parte nativa por el puente «PilotoApp» (JavascriptInterface).
// La app avisa de cada cambio llamando a window.__pilotoApp(jsonEnTexto).

export type Fase = 'bloqueado' | 'vincular' | 'manual' | 'vinculando' | 'lista' | 'buscando' | 'error' | 'conectado';

export interface PcPublico {
  pc: string;
  nombre: string;
  ultimoUso: number;          // ms
  internet: boolean;          // tiene cita: se le puede encontrar desde cualquier red
  encender?: boolean;         // el móvil sabe encenderlo (Wake-on-LAN) desde la WiFi de casa
  ruta: '' | 'wifi' | 'internet';
}

export interface Encontrado {
  base: string;
  nombre: string;
  pc: string;
}

export interface Estado {
  fase: Fase;
  paso: '' | 'wifi' | 'internet' | 'encendiendo';
  bloqueado: boolean;
  buscandoWifi: boolean;
  vinculando: string;
  pcs: PcPublico[];
  actual?: PcPublico;
  ruta?: 'wifi' | 'internet';
  error?: { codigo: string; texto: string };
  encontrados: Encontrado[];
  actualizacion?: { versionCode: number; versionName: string; url: string };
  encendiendoDesde?: number;  // ms: se mandó el paquete mágico y se espera a que PilotoPC responda
  encendiendoMs?: number;
}

export interface PuenteApp {
  estado(): string;
  version?(): string;
  vincular(texto: string): void;
  escanear?(id: string): void;
  buscarEnWifi(): void;
  vincularCodigo(base: string, codigo: string): void;
  anadir(): void;
  conectar(pc: string): void;
  reintentar(): void;
  verLista(): void;
  olvidar(pc: string): void;
  desbloquear(): void;
  actualizar?(): void;
  encender?(pc: string): void;
  [k: string]: unknown;
}

declare global {
  interface Window {
    __pilotoApp?: (json: string) => void;
    __pilotoAtras?: () => boolean;
  }
}

export function puente(): PuenteApp | null {
  const p = window.PilotoApp as unknown as PuenteApp | undefined;
  return p && typeof p.estado === 'function' && typeof p.conectar === 'function' ? p : null;
}

export function leerEstado(): Estado | null {
  try {
    const p = puente();
    return p ? (JSON.parse(p.estado()) as Estado) : null;
  } catch {
    return null;
  }
}

/** Llama al puente sin romper la interfaz si algo falla en el lado nativo. */
export function llamar<K extends keyof PuenteApp>(nombre: K, ...args: unknown[]) {
  try {
    const f = puente()?.[nombre];
    if (typeof f === 'function') (f as (...a: unknown[]) => unknown).apply(puente(), args);
  } catch (e) {
    console.error('Puente', String(nombre), e);
  }
}

/** «ab cd-ef gh» → «ABCD-EFGH» mientras se escribe. */
export function formatearCodigo(texto: string): string {
  const limpio = texto.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 8);
  return limpio.length > 4 ? limpio.slice(0, 4) + '-' + limpio.slice(4) : limpio;
}

export function haceCuantoMs(ms: number): string {
  if (!ms) return '';
  const s = (Date.now() - ms) / 1000;
  if (s < 90) return 'ahora';
  if (s < 3600) return `hace ${Math.round(s / 60)} min`;
  if (s < 86400) return `hace ${Math.round(s / 3600)} h`;
  const d = Math.round(s / 86400);
  if (d < 30) return d === 1 ? 'ayer' : `hace ${d} días`;
  return new Date(ms).toLocaleDateString('es-ES', { day: 'numeric', month: 'short' });
}
