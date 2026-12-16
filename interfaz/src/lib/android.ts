// La interfaz del PC cuando va dentro de la app Android (por su pasarela local, mismo origen).
// Aquí está todo lo que se le pide a la parte nativa y lo que ella nos pide a nosotros (botón «atrás», abrir
// los avisos desde una notificación…). En el PC y en el navegador no hace nada.
import { conexion } from './api';
import { rutas } from './rutas.svelte';

export interface AjustesApp {
  version: string;
  versionCode: number;
  huella: boolean;
  huellaPosible: boolean;     // el móvil tiene huella o bloqueo de pantalla
  avisos: boolean;
  avisosPermitidos: boolean;  // Android deja enseñar notificaciones
  pcs: number;
  ruta: 'wifi' | 'internet' | '';
  actualizacion: { versionCode: number; versionName: string } | null;
}

interface PuenteNativo {
  llaveRechazada?: () => void;
  cambiarPc?: () => void;
  olvidarEste?: () => void;
  pantallaCompleta?: (si: boolean, horizontal: boolean) => void;
  mantenerEncendida?: (si: boolean) => void;
  ajustesApp?: () => string;
  cambiarAjusteApp?: (clave: string, valor: boolean) => void;
  actualizar?: () => void;
  leerPortapapeles?: () => string;
  // compartir la pantalla del móvil con el PC (app 2.2+)
  espejoEstado?: () => string;
  espejoEmpezar?: () => void;
  espejoParar?: () => void;
  espejoAccesibilidad?: () => void;
  espejoInfoApp?: () => void;
}

/** Cómo va «compartir la pantalla con el PC» en esta app. */
export interface EstadoEspejo {
  fase: '' | 'conectando' | 'esperando' | 'viendo' | 'reconectando' | 'fin';
  detalle: string;
  pc: string;          // id del PC con el que comparte
  nombre: string;
  toques: boolean;     // la accesibilidad de PilotoPC está activa
  android: number;     // versión de Android (API)
}

declare global {
  interface Window {
    __pilotoAtras?: () => boolean;
    __pilotoAbrir?: (que: string) => void;
    __pilotoAjustesApp?: (json: string) => void;
    __pilotoEspejo?: (json: string) => void;
  }
}

/** El puente nativo, solo dentro de la app. */
export function nativo(): PuenteNativo | null {
  return conexion.android && window.PilotoApp ? (window.PilotoApp as unknown as PuenteNativo) : null;
}

export function llamarNativo<K extends keyof PuenteNativo>(nombre: K, ...args: unknown[]): unknown {
  const p = nativo();
  const f = p?.[nombre];
  if (typeof f !== 'function') return undefined;
  try {
    return (f as (...a: unknown[]) => unknown).apply(p, args);
  } catch (e) {
    console.error('Puente', nombre, e);
    return undefined;
  }
}

export function leerAjustesApp(): AjustesApp | null {
  const crudo = llamarNativo('ajustesApp');
  if (typeof crudo !== 'string' || !crudo) return null;
  try {
    return JSON.parse(crudo) as AjustesApp;
  } catch {
    return null;
  }
}

// ------------------------------------------------------------------ botón «atrás» ----
const manejadores: (() => boolean)[] = [];

/** Algo abierto (pantalla completa, un panel…) que el botón «atrás» debe cerrar antes que nada. */
export function alPulsarAtras(f: () => boolean): () => void {
  manejadores.push(f);
  return () => {
    const i = manejadores.lastIndexOf(f);
    if (i >= 0) manejadores.splice(i, 1);
  };
}

/** Lo que hace el botón «atrás» de Android. false = nada que cerrar: la app se va al fondo. */
export function atras(): boolean {
  const dialogos = document.querySelectorAll<HTMLDialogElement>('dialog[open]');
  if (dialogos.length) {
    dialogos[dialogos.length - 1].close();       // las hojas se enteran por «close»
    return true;
  }
  for (let i = manejadores.length - 1; i >= 0; i--) {
    try {
      if (manejadores[i]()) return true;
    } catch {
      /* seguir con el siguiente */
    }
  }
  if (rutas.sub) {
    rutas.ir(rutas.seccion);
    return true;
  }
  if (rutas.seccion !== 'inicio') {
    rutas.ir('inicio');
    return true;
  }
  return false;
}

/** Engancha lo que la app nativa llama en la página. `abrirAvisos`: desde una notificación. */
export function iniciarAndroid(abrirAvisos: () => void) {
  if (!conexion.android) return;
  document.documentElement.classList.add('en-app');
  window.__pilotoAtras = atras;
  window.__pilotoAbrir = (que: string) => {
    if (que === 'avisos') abrirAvisos();
    else if (/^[a-z]+(\/[a-z0-9_-]+)?$/.test(que)) rutas.ir(que);
  };
}
