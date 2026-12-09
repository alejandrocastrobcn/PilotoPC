// Voz: dictar con el micrófono de este dispositivo y leer en voz alta.
//  · Navegador: Web Speech API (Chrome, Edge, Safari). Necesita conexión segura (https o el propio PC).
//  · App Android: el reconocimiento de voz del sistema, por el puente «PilotoApp.escuchar».
import { conexion } from './api';

interface PuenteVoz {
  escuchar?: (id: string) => void;
  pararEscucha?: () => void;
  hablar?: (texto: string) => void;
  callar?: () => void;
}
type TipoVoz = 'parcial' | 'final' | 'error' | 'fin';

/* eslint-disable @typescript-eslint/no-explicit-any */
declare global {
  interface Window {
    __pilotoVoz?: (id: string, tipo: TipoVoz, texto: string) => void;
    SpeechRecognition?: any;
    webkitSpeechRecognition?: any;
  }
}

const puente = () => window.PilotoApp as PuenteVoz | undefined;
const Reconocedor = () => window.SpeechRecognition || window.webkitSpeechRecognition;

export function dictadoDisponible(): boolean {
  if (conexion.android && typeof puente()?.escuchar === 'function') return true;
  return !!Reconocedor();
}

const ERRORES: Record<string, string> = {
  'not-allowed': 'Permite el micrófono para dictar (icono del candado en la barra de direcciones).',
  'service-not-allowed': 'Este navegador no deja usar el dictado aquí.',
  'no-speech': 'No te he oído. Vuelve a probar.',
  'audio-capture': 'No encuentro ningún micrófono.',
  network: 'El dictado del navegador necesita internet.',
  'language-not-supported': 'Este navegador no sabe dictar en español.',
};

const oyentes = new Map<string, (tipo: TipoVoz, texto: string) => void>();
window.__pilotoVoz = (id, tipo, texto) => oyentes.get(id)?.(tipo, texto);

/** Un micrófono por cuadro de texto: `escuchando` y `parcial` son reactivos. */
export class Microfono {
  escuchando = $state(false);
  parcial = $state('');
  private rec: any = null;
  private id = '';

  constructor(private alTexto: (texto: string) => void, private alError: (texto: string) => void) {}

  alternar() {
    if (this.escuchando) this.parar();
    else this.empezar();
  }

  empezar() {
    if (this.escuchando) return;
    this.parcial = '';
    const p = puente();
    if (conexion.android && typeof p?.escuchar === 'function') {
      this.id = 'v' + Math.random().toString(36).slice(2, 9);
      oyentes.set(this.id, (tipo, texto) => {
        if (tipo === 'parcial') this.parcial = texto;
        else if (tipo === 'final') {
          this.parcial = '';
          if (texto.trim()) this.alTexto(texto.trim());
        } else {
          if (tipo === 'error' && texto) this.alError(texto);
          this.terminar();
        }
      });
      this.escuchando = true;
      p.escuchar(this.id);
      return;
    }
    const R = Reconocedor();
    if (!R) {
      this.alError('Este navegador no sabe dictar. Prueba con Chrome o Edge, o usa el micrófono del teclado.');
      return;
    }
    if (!window.isSecureContext) {
      this.alError('El dictado solo funciona con conexión segura: entra por «Desde cualquier red» (https).');
      return;
    }
    let r: any;
    try {
      r = new R();
    } catch {
      this.alError('No se pudo usar el micrófono.');
      return;
    }
    r.lang = 'es-ES';
    r.interimResults = true;
    r.continuous = false;
    r.maxAlternatives = 1;
    r.onresult = (e: any) => {
      let fin = '';
      let medio = '';
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0]?.transcript ?? '';
        if (e.results[i].isFinal) fin += t;
        else medio += t;
      }
      this.parcial = medio;
      if (fin.trim()) {
        this.parcial = '';
        this.alTexto(fin.trim());
      }
    };
    r.onerror = (e: any) => {
      if (e.error !== 'aborted') this.alError(ERRORES[e.error] ?? `El dictado falló (${e.error}).`);
    };
    r.onend = () => this.terminar();
    this.rec = r;
    this.escuchando = true;
    try {
      r.start();
    } catch {
      this.terminar();
    }
  }

  parar() {
    if (this.rec) {
      try {
        this.rec.stop();
      } catch { /* nada */ }
    }
    if (this.id) puente()?.pararEscucha?.();
    this.terminar();
  }

  private terminar() {
    this.escuchando = false;
    this.parcial = '';
    this.rec = null;
    if (this.id) oyentes.delete(this.id);
    this.id = '';
  }
}

/** Junta un trozo dictado al texto que ya había (con espacio y mayúscula donde toca). */
export function juntar(previo: string, dictado: string): string {
  if (!previo.trim()) return dictado.charAt(0).toUpperCase() + dictado.slice(1);
  const sep = /[\s\n]$/.test(previo) ? '' : ' ';
  return previo + sep + (/[.!?]\s*$/.test(previo) ? dictado.charAt(0).toUpperCase() + dictado.slice(1) : dictado);
}

// ------------------------------------------------------------------ leer en voz alta ----
export function lecturaDisponible(): boolean {
  return (conexion.android && typeof puente()?.hablar === 'function') || 'speechSynthesis' in window;
}

let vozEs: SpeechSynthesisVoice | null = null;
function elegirVoz() {
  const voces = speechSynthesis.getVoices();
  vozEs = voces.find((v) => v.lang === 'es-ES' && /natural|neural|online/i.test(v.name))
    ?? voces.find((v) => v.lang === 'es-ES') ?? voces.find((v) => v.lang.startsWith('es')) ?? null;
}
if ('speechSynthesis' in window) {
  elegirVoz();
  speechSynthesis.addEventListener?.('voiceschanged', elegirVoz);
}

/** Lee un texto en voz alta (sin emojis ni rutas largas). Devuelve una función para callarlo. */
export function leerEnVozAlta(texto: string): () => void {
  const limpio = texto
    .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}]/gu, '')
    .replace(/https?:\/\/\S+/g, 'un enlace')
    .replace(/[A-Z]:\\\S+/g, 'una carpeta')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 1200);
  if (!limpio) return () => {};
  const p = puente();
  if (conexion.android && typeof p?.hablar === 'function') {
    p.hablar(limpio);
    return () => p.callar?.();
  }
  if (!('speechSynthesis' in window)) return () => {};
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(limpio);
  u.lang = 'es-ES';
  if (vozEs) u.voice = vozEs;
  u.rate = 1.03;
  speechSynthesis.speak(u);
  return () => speechSynthesis.cancel();
}

const CLAVE_LEER = 'pilotopc.voz.leer';
export function leerAlTerminar(): boolean {
  try {
    return localStorage.getItem(CLAVE_LEER) === '1';
  } catch {
    return false;
  }
}
export function ponerLeerAlTerminar(si: boolean) {
  try {
    localStorage.setItem(CLAVE_LEER, si ? '1' : '0');
  } catch { /* nada */ }
}
