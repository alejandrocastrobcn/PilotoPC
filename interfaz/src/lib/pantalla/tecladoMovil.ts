// Teclado del móvil → PC.
//
// El teclado del móvil (Gboard, Samsung…) no avisa tecla a tecla: escribe en un campo de texto,
// corrige palabras, dicta por voz, pega emojis… Por eso se usa un campo invisible y, cada vez que
// cambia, se compara con lo que había: lo que sobra se borra en el PC y lo nuevo se escribe.
// El campo empieza con relleno para que «borrar» funcione aunque no se haya escrito nada.
import { traducir, type Mod } from './teclas';

const RELLENO = '_'.repeat(48);

export interface Salida {
  texto(t: string): void;
  borrar(n: number): void;
  tecla(tecla: string, mods: Mod[]): void;
  modsPegados(): Mod[];
}

export class TecladoMovil {
  private previo = RELLENO;
  private componiendo = false;
  private quitar: (() => void)[] = [];

  constructor(private el: HTMLTextAreaElement, private s: Salida) {
    const on = <K extends keyof HTMLElementEventMap>(t: K, f: (e: HTMLElementEventMap[K]) => void) => {
      el.addEventListener(t, f as EventListener);
      this.quitar.push(() => el.removeEventListener(t, f as EventListener));
    };
    on('input', () => this.alEscribir());
    on('compositionstart', () => (this.componiendo = true));
    on('compositionend', () => {
      this.componiendo = false;
      this.alEscribir();
    });
    on('keydown', (e) => this.alPulsar(e));
    on('focus', () => this.reiniciar());
    this.reiniciar();
  }

  destruir() {
    for (const f of this.quitar) f();
  }

  reiniciar() {
    this.el.value = RELLENO;
    this.previo = RELLENO;
    try {
      this.el.setSelectionRange(RELLENO.length, RELLENO.length);
    } catch {
      /* nada */
    }
  }

  private alEscribir() {
    const nuevo = this.el.value;
    const viejo = this.previo;
    if (nuevo === viejo) return;
    let i = 0;
    const m = Math.min(nuevo.length, viejo.length);
    while (i < m && nuevo[i] === viejo[i]) i++;
    // no partir un emoji (par sustituto) por la mitad
    if (i > 0 && i < m && isAlto(nuevo.charCodeAt(i - 1))) i--;
    const borrados = [...viejo.slice(i)].length;
    const escrito = nuevo.slice(i);
    this.previo = nuevo;
    if (borrados) this.s.borrar(borrados);
    if (escrito) {
      const mods = [...escrito].length === 1 && escrito !== '\n' ? this.s.modsPegados() : [];
      if (mods.length) this.s.tecla(escrito.toLowerCase(), mods);   // Ctrl marcado en la barra + «c» = Ctrl+C
      else this.s.texto(escrito);
    }
    if (!this.componiendo && (nuevo.length < 16 || nuevo.length > 400)) this.reiniciar();
  }

  /** Teclado físico conectado al móvil: flechas, Esc, atajos… que no cambian el campo. */
  private alPulsar(e: KeyboardEvent) {
    const o = traducir(e);
    if (!o || o.t !== 'tecla') return;
    if ((o.tecla === 'backspace' || o.tecla === 'enter') && o.mods.length === 0) return;   // ya llegan por el campo
    e.preventDefault();
    const extra = this.s.modsPegados().filter((m) => !o.mods.includes(m));
    this.s.tecla(o.tecla, [...o.mods, ...extra]);
  }
}

function isAlto(c: number) {
  return c >= 0xd800 && c <= 0xdbff;
}
