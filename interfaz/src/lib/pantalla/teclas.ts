// Teclado → órdenes para el PC.
//
//  · Lo que se escribe (letras, ñ, tildes, emojis…) va como texto: aparece tal cual en el PC,
//    tenga el teclado que tenga cada aparato.
//  · Las teclas especiales y los atajos (Ctrl+C, Alt+Tab…) van como pulsaciones con modificadores.

export type Mod = 'ctrl' | 'alt' | 'shift' | 'win';
export type Orden = { t: 'texto'; texto: string } | { t: 'tecla'; tecla: string; mods: Mod[] };

const ESPECIALES: Record<string, string> = {
  Enter: 'enter', Escape: 'esc', Tab: 'tab', Backspace: 'backspace', Delete: 'delete', Insert: 'insert',
  Home: 'home', End: 'end', PageUp: 'pageup', PageDown: 'pagedown', ArrowLeft: 'left', ArrowUp: 'up',
  ArrowRight: 'right', ArrowDown: 'down', ContextMenu: 'menu', PrintScreen: 'printscreen', CapsLock: 'capslock',
  NumLock: 'numlock', AudioVolumeUp: 'volumeup', AudioVolumeDown: 'volumedown', AudioVolumeMute: 'volumemute',
  MediaPlayPause: 'playpause', MediaTrackNext: 'nexttrack', MediaTrackPrevious: 'prevtrack', MediaStop: 'stop',
  ...Object.fromEntries(Array.from({ length: 24 }, (_, i) => [`F${i + 1}`, `f${i + 1}`])),
};
const MODIFICADORES = new Set(['Shift', 'Control', 'Alt', 'AltGraph', 'Meta', 'OS', 'Hyper', 'Super']);

export function modsDe(e: KeyboardEvent | MouseEvent): Mod[] {
  const m: Mod[] = [];
  if (e.ctrlKey) m.push('ctrl');
  if (e.altKey) m.push('alt');
  if (e.shiftKey) m.push('shift');
  if (e.metaKey) m.push('win');
  return m;
}

/** Tecla «de verdad» para un atajo: la letra o número que hay en esa posición (KeyC → c). */
function base(e: KeyboardEvent): string {
  const c = e.code || '';
  if (/^Key[A-Z]$/.test(c)) return c.slice(3).toLowerCase();
  if (/^Digit\d$/.test(c)) return c.slice(5);
  if (c === 'Space') return 'space';
  return e.key.length === 1 ? e.key.toLowerCase() : e.key;
}

export function esModificador(e: KeyboardEvent) {
  return MODIFICADORES.has(e.key);
}

/** Traduce una pulsación del teclado físico. null = no mandar nada. */
export function traducir(e: KeyboardEvent): Orden | null {
  if (e.isComposing || e.key === 'Dead' || e.key === 'Unidentified' || e.key === 'Process') return null;
  if (MODIFICADORES.has(e.key)) return null;
  const mods = modsDe(e);
  const especial = ESPECIALES[e.key];
  if (especial) return { t: 'tecla', tecla: especial, mods };
  if ([...e.key].length === 1) {
    const altGr = e.getModifierState?.('AltGraph') || (e.ctrlKey && e.altKey && !/^[a-z0-9]$/i.test(e.key));
    if (altGr || (!e.ctrlKey && !e.altKey && !e.metaKey)) {
      return e.key === ' ' && mods.includes('shift') && mods.length > 1
        ? { t: 'tecla', tecla: 'space', mods }
        : { t: 'texto', texto: e.key };
    }
    return { t: 'tecla', tecla: base(e), mods };
  }
  return null;
}

// --------------------------------------------------------- barra de teclas ----
export interface TeclaBarra {
  id: string;
  etiqueta: string;
  titulo?: string;
  tecla?: string;
  mods?: Mod[];
  mod?: Mod;             // es un modificador «pegajoso»
  ancho?: number;
}

export const FILA: TeclaBarra[] = [
  { id: 'esc', etiqueta: 'Esc', tecla: 'esc', titulo: 'Escape' },
  { id: 'tab', etiqueta: 'Tab', tecla: 'tab', titulo: 'Tabulador' },
  { id: 'ctrl', etiqueta: 'Ctrl', mod: 'ctrl', titulo: 'Control (toca una vez para la siguiente tecla; dos veces para dejarla fija)' },
  { id: 'alt', etiqueta: 'Alt', mod: 'alt', titulo: 'Alt' },
  { id: 'shift', etiqueta: '⇧', mod: 'shift', titulo: 'Mayúsculas' },
  { id: 'win', etiqueta: '⊞', mod: 'win', titulo: 'Tecla Windows' },
  { id: 'left', etiqueta: '←', tecla: 'left', titulo: 'Flecha izquierda' },
  { id: 'up', etiqueta: '↑', tecla: 'up', titulo: 'Flecha arriba' },
  { id: 'down', etiqueta: '↓', tecla: 'down', titulo: 'Flecha abajo' },
  { id: 'right', etiqueta: '→', tecla: 'right', titulo: 'Flecha derecha' },
  { id: 'delete', etiqueta: 'Supr', tecla: 'delete', titulo: 'Suprimir' },
];

export interface Grupo { titulo: string; teclas: TeclaBarra[] }

export const GRUPOS: Grupo[] = [
  {
    titulo: 'Atajos',
    teclas: [
      { id: 'copiar', etiqueta: 'Copiar', tecla: 'c', mods: ['ctrl'], titulo: 'Ctrl+C' },
      { id: 'pegar', etiqueta: 'Pegar', tecla: 'v', mods: ['ctrl'], titulo: 'Ctrl+V' },
      { id: 'cortar', etiqueta: 'Cortar', tecla: 'x', mods: ['ctrl'], titulo: 'Ctrl+X' },
      { id: 'deshacer', etiqueta: 'Deshacer', tecla: 'z', mods: ['ctrl'], titulo: 'Ctrl+Z' },
      { id: 'rehacer', etiqueta: 'Rehacer', tecla: 'y', mods: ['ctrl'], titulo: 'Ctrl+Y' },
      { id: 'todo', etiqueta: 'Seleccionar todo', tecla: 'a', mods: ['ctrl'], titulo: 'Ctrl+A' },
      { id: 'buscar', etiqueta: 'Buscar', tecla: 'f', mods: ['ctrl'], titulo: 'Ctrl+F' },
      { id: 'guardar', etiqueta: 'Guardar', tecla: 's', mods: ['ctrl'], titulo: 'Ctrl+S' },
    ],
  },
  {
    titulo: 'Ventanas',
    teclas: [
      { id: 'alttab', etiqueta: 'Cambiar ventana', tecla: 'tab', mods: ['alt'], titulo: 'Alt+Tab' },
      { id: 'escritorio', etiqueta: 'Ver escritorio', tecla: 'd', mods: ['win'], titulo: 'Windows+D' },
      { id: 'cerrar', etiqueta: 'Cerrar ventana', tecla: 'f4', mods: ['alt'], titulo: 'Alt+F4' },
      { id: 'inicio-menu', etiqueta: 'Menú Inicio', tecla: 'win', titulo: 'Tecla Windows' },
      { id: 'tareas', etiqueta: 'Administrador de tareas', tecla: 'esc', mods: ['ctrl', 'shift'], titulo: 'Ctrl+Mayús+Esc' },
      { id: 'bloquear', etiqueta: 'Bloquear el PC', tecla: 'l', mods: ['win'], titulo: 'Windows+L' },
      { id: 'captura', etiqueta: 'Recorte', tecla: 's', mods: ['win', 'shift'], titulo: 'Windows+Mayús+S' },
      { id: 'explorador', etiqueta: 'Explorador', tecla: 'e', mods: ['win'], titulo: 'Windows+E' },
    ],
  },
  {
    titulo: 'Teclas',
    teclas: [
      { id: 'home', etiqueta: 'Inicio', tecla: 'home' },
      { id: 'end', etiqueta: 'Fin', tecla: 'end' },
      { id: 'pageup', etiqueta: 'RePág', tecla: 'pageup', titulo: 'Página arriba' },
      { id: 'pagedown', etiqueta: 'AvPág', tecla: 'pagedown', titulo: 'Página abajo' },
      { id: 'insert', etiqueta: 'Insert', tecla: 'insert' },
      { id: 'printscreen', etiqueta: 'Impr Pant', tecla: 'printscreen', titulo: 'Imprimir pantalla' },
      { id: 'menu', etiqueta: 'Menú', tecla: 'menu', titulo: 'Tecla de menú (como el clic derecho)' },
      { id: 'enter', etiqueta: 'Intro', tecla: 'enter' },
      ...Array.from({ length: 12 }, (_, i) => ({ id: `f${i + 1}`, etiqueta: `F${i + 1}`, tecla: `f${i + 1}` })),
    ],
  },
  {
    titulo: 'Sonido y música',
    teclas: [
      { id: 'voldown', etiqueta: 'Bajar volumen', tecla: 'volumedown' },
      { id: 'volup', etiqueta: 'Subir volumen', tecla: 'volumeup' },
      { id: 'mute', etiqueta: 'Silenciar', tecla: 'volumemute' },
      { id: 'play', etiqueta: 'Play / Pausa', tecla: 'playpause' },
      { id: 'prev', etiqueta: 'Anterior', tecla: 'prevtrack' },
      { id: 'next', etiqueta: 'Siguiente', tecla: 'nexttrack' },
    ],
  },
];

/** Para grabar un atajo (botones rápidos): la tecla principal y sus modificadores. */
export function atajoDe(e: KeyboardEvent): { tecla: string; mods: Mod[] } | null {
  if (MODIFICADORES.has(e.key) || e.key === 'Dead' || e.isComposing) return null;
  const especial = ESPECIALES[e.key] ?? (e.code === 'Space' ? 'space' : null);
  const tecla = especial ?? base(e);
  if (!tecla || (!especial && [...tecla].length !== 1)) return null;
  return { tecla, mods: modsDe(e) };
}

const NOMBRES_TECLA: Record<string, string> = {
  enter: 'Intro', esc: 'Esc', tab: 'Tab', backspace: '⌫', delete: 'Supr', insert: 'Insert', home: 'Inicio', end: 'Fin',
  pageup: 'RePág', pagedown: 'AvPág', left: '←', up: '↑', right: '→', down: '↓', space: 'Espacio', menu: 'Menú',
  printscreen: 'ImprPant', volumeup: 'Vol +', volumedown: 'Vol −', volumemute: 'Silencio', playpause: '⏯',
  nexttrack: '⏭', prevtrack: '⏮',
};
const NOMBRES_MOD: Record<Mod, string> = { ctrl: 'Ctrl', alt: 'Alt', shift: 'Mayús', win: 'Win' };

export function nombreAtajo(tecla: string, mods: string[] = []): string {
  const t = NOMBRES_TECLA[tecla] ?? (tecla.length === 1 ? tecla.toUpperCase() : tecla.toUpperCase());
  return [...(['win', 'ctrl', 'alt', 'shift'] as Mod[]).filter((m) => mods.includes(m)).map((m) => NOMBRES_MOD[m]), t].join(' + ');
}
