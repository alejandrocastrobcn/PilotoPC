// Gestos sobre la pantalla del PC.
//
// Con el dedo, modo «Tocar» (como una pantalla táctil):
//   toque = clic · doble toque = doble clic · mantener y soltar = clic derecho · mantener y mover = arrastrar
//   un dedo = desplazar (o mover la vista si hay zoom) · dos dedos = desplazar · toque con dos dedos = clic derecho
//   pellizcar = zoom · toque con tres dedos = teclado
// Con el dedo, modo «Ratón» (como el touchpad de un portátil):
//   mover el dedo = mover el puntero · toque = clic en el puntero · el resto igual que arriba
// Con ratón o lápiz: todo directo (botones, rueda, arrastrar). Ctrl + rueda o pellizco del touchpad = zoom.
import type { Mod } from './teclas';

export type ModoTactil = 'tocar' | 'raton';
export interface Vista { escala: number; tx: number; ty: number }
export interface Rect { x: number; y: number; w: number; h: number }
export type Marca = 'toque' | 'mantener' | 'arrastrar' | 'derecho';

export interface Anfitrion {
  area: HTMLElement;
  modo(): ModoTactil;
  base(): Rect;                                   // dónde está la imagen sin zoom (relativo al área)
  vista(): Vista;
  ponerVista(v: Vista): void;
  monitor(): { ancho: number; alto: number };
  cursor(): { x: number; y: number };            // posición del puntero del PC (0..1)
  moverCursorLocal(x: number, y: number): void;  // modo ratón: se pinta ya, sin esperar al PC
  mover(x: number, y: number): void;
  entrada(o: Record<string, unknown>): void;
  modsPegados(): Mod[];                           // Ctrl/Alt/⇧/⊞ marcados en la barra (se gastan al usarlos)
  marca(tipo: Marca, x: number, y: number): void;
  vibrar(ms: number): void;
  tresDedos(): void;
  alTocar?(): void;
}

type Toque = { x: number; y: number; x0: number; y0: number; t: number };
type Gesto = 'nada' | 'uno' | 'mantener' | 'arrastre' | 'deslizar' | 'dos' | 'pellizco' | 'desplazar2' | 'tres' | 'fin';

const HOLGURA = 10;          // px que se puede mover el dedo sin que deje de ser un toque
const MANTENER_MS = 480;
const DOBLE_MS = 420;
const DOBLE_PX = 28;
const ESCALA_MAX = 6;
const BOTON = ['izq', 'med', 'der'];

export class Gestos {
  private toques = new Map<number, Toque>();
  private gesto: Gesto = 'nada';
  private inicio = 0;
  private maxDedos = 0;
  private temporizador: ReturnType<typeof setTimeout> | null = null;
  private origen = { x: 0, y: 0 };               // dónde empezó (pantalla)
  private origenPC = { x: 0, y: 0 };             // y en el PC (0..1)
  private ultimo = { x: 0, y: 0, t: 0 };
  private vel = { x: 0, y: 0 };
  private dist0 = 0;
  private medio0 = { x: 0, y: 0 };
  private vista0: Vista = { escala: 1, tx: 0, ty: 0 };
  private movido = false;
  private toqueAnterior = { t: 0, x: 0, y: 0, px: 0, py: 0 };
  private rueda = { x: 0, y: 0 };
  private ruedaTimer: ReturnType<typeof setTimeout> | null = null;
  private inercia = 0;
  private botonesRaton = new Set<number>();
  private modsRaton: Mod[] = [];
  private quitar: (() => void)[] = [];

  constructor(private a: Anfitrion) {
    const el = a.area;
    const on = <K extends keyof HTMLElementEventMap>(t: K, f: (e: HTMLElementEventMap[K]) => void, o?: AddEventListenerOptions) => {
      el.addEventListener(t, f as EventListener, o);
      this.quitar.push(() => el.removeEventListener(t, f as EventListener, o));
    };
    on('pointerdown', (e) => this.abajo(e));
    on('pointermove', (e) => this.mueve(e));
    on('pointerup', (e) => this.arriba(e));
    on('pointercancel', (e) => this.arriba(e, true));
    on('lostpointercapture', (e) => this.perdido(e));
    on('wheel', (e) => this.alRodar(e), { passive: false });
    on('contextmenu', (e) => e.preventDefault());
    on('auxclick', (e) => e.preventDefault());
  }

  destruir() {
    for (const f of this.quitar) f();
    this.pararInercia();
    if (this.temporizador) clearTimeout(this.temporizador);
    if (this.ruedaTimer) clearTimeout(this.ruedaTimer);
    this.soltarRaton();
  }

  // -------------------------------------------------------------- geometría ----
  private local(e: { clientX: number; clientY: number }) {
    const r = this.a.area.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  /** Punto del área → punto del PC (0..1). */
  aPC(p: { x: number; y: number }) {
    const b = this.a.base();
    const v = this.a.vista();
    return {
      x: Math.min(1, Math.max(0, (p.x - b.x - v.tx) / v.escala / b.w)),
      y: Math.min(1, Math.max(0, (p.y - b.y - v.ty) / v.escala / b.h)),
    };
  }

  /** Punto del PC (0..1) → punto del área. */
  aArea(p: { x: number; y: number }) {
    const b = this.a.base();
    const v = this.a.vista();
    return { x: b.x + v.tx + p.x * b.w * v.escala, y: b.y + v.ty + p.y * b.h * v.escala };
  }

  /** Zoom alrededor de un punto del área (lo que hay bajo él no se mueve). */
  zoom(escala: number, foco: { x: number; y: number }, desde: Vista = this.a.vista(), desplazar = { x: 0, y: 0 }) {
    const b = this.a.base();
    const s = Math.min(ESCALA_MAX, Math.max(1, escala));
    const u = (foco.x - b.x - desde.tx) / desde.escala;
    const w = (foco.y - b.y - desde.ty) / desde.escala;
    this.a.ponerVista({ escala: s, tx: foco.x + desplazar.x - b.x - s * u, ty: foco.y + desplazar.y - b.y - s * w });
  }

  private conMods(o: Record<string, unknown>) {
    const mods = this.a.modsPegados();
    for (const m of mods) this.a.entrada({ t: 'tecla_abajo', tecla: m });
    this.a.entrada(o);
    for (const m of [...mods].reverse()) this.a.entrada({ t: 'tecla_arriba', tecla: m });
  }

  // --------------------------------------------------------------- punteros ----
  private abajo(e: PointerEvent) {
    this.a.alTocar?.();
    if (e.pointerType !== 'touch') return this.ratonAbajo(e);
    e.preventDefault();
    this.pararInercia();
    try {
      this.a.area.setPointerCapture(e.pointerId);
    } catch {
      /* nada */
    }
    const p = this.local(e);
    this.toques.set(e.pointerId, { ...p, x0: p.x, y0: p.y, t: performance.now() });
    const n = this.toques.size;
    this.maxDedos = Math.max(this.maxDedos, n);
    if (n === 1) {
      this.gesto = 'uno';
      this.movido = false;
      this.inicio = performance.now();
      this.origen = p;
      this.origenPC = this.a.modo() === 'tocar' ? this.aPC(p) : this.a.cursor();
      this.ultimo = { ...p, t: performance.now() };
      this.vel = { x: 0, y: 0 };
      this.temporizador = setTimeout(() => this.alMantener(), MANTENER_MS);
    } else if (n === 2) {
      if (this.gesto === 'arrastre') return;           // arrastrando: el 2.º dedo no cuenta
      this.cancelarMantener();
      if (this.gesto === 'deslizar' || this.gesto === 'uno' || this.gesto === 'mantener' || this.gesto === 'nada') {
        this.gesto = 'dos';
        const [t1, t2] = [...this.toques.values()];
        this.dist0 = Math.hypot(t1.x - t2.x, t1.y - t2.y) || 1;
        this.medio0 = { x: (t1.x + t2.x) / 2, y: (t1.y + t2.y) / 2 };
        this.ultimo = { ...this.medio0, t: performance.now() };
        this.vista0 = { ...this.a.vista() };
        this.movido = false;
      }
    } else if (n === 3 && this.gesto !== 'arrastre') {
      this.cancelarMantener();
      this.gesto = 'tres';
      this.movido = false;
    }
  }

  private mueve(e: PointerEvent) {
    if (e.pointerType !== 'touch') return this.ratonMueve(e);
    const t = this.toques.get(e.pointerId);
    if (!t) return;
    e.preventDefault();
    const p = this.local(e);
    t.x = p.x;
    t.y = p.y;
    const ahora = performance.now();
    switch (this.gesto) {
      case 'uno':
        if (Math.hypot(p.x - t.x0, p.y - t.y0) > HOLGURA) {
          this.cancelarMantener();
          this.gesto = 'deslizar';
          this.movido = true;
          this.deslizar(p, ahora);
        }
        break;
      case 'deslizar':
        this.deslizar(p, ahora);
        break;
      case 'mantener':
        if (Math.hypot(p.x - t.x0, p.y - t.y0) > HOLGURA) {
          this.gesto = 'arrastre';
          this.movido = true;
          const inicio = this.a.modo() === 'tocar' ? { b: 'izq', ...this.origenPC } : { b: 'izq' };
          this.a.entrada({ t: 'boton', abajo: true, ...inicio });
          this.a.marca('arrastrar', this.origen.x, this.origen.y);
          this.a.vibrar(8);
          this.ultimo = { ...p, t: ahora };
          this.arrastrar(p, ahora);
        }
        break;
      case 'arrastre':
        this.arrastrar(p, ahora);
        break;
      case 'dos':
      case 'pellizco':
      case 'desplazar2':
        this.dosDedos(ahora);
        break;
      case 'tres':
        if (Math.hypot(p.x - t.x0, p.y - t.y0) > HOLGURA * 2) this.movido = true;
        break;
    }
  }

  private arriba(e: PointerEvent, cancelado = false) {
    if (e.pointerType !== 'touch') return this.ratonArriba(e);
    const t = this.toques.get(e.pointerId);
    if (!t) return;
    this.toques.delete(e.pointerId);
    const quedan = this.toques.size;
    const dura = performance.now() - this.inicio;
    switch (this.gesto) {
      case 'uno':
        this.cancelarMantener();
        if (!cancelado && quedan === 0) this.toque();
        break;
      case 'mantener':
        if (!cancelado && quedan === 0) {
          const o = this.a.modo() === 'tocar' ? { ...this.origenPC } : {};
          this.conMods({ t: 'clic', b: 'der', ...o });
          this.a.marca('derecho', this.origen.x, this.origen.y);
        }
        break;
      case 'arrastre':
        if (quedan === 0) {
          const o = this.a.modo() === 'tocar' ? this.aPC(t) : {};
          this.a.entrada({ t: 'boton', b: 'izq', abajo: false, ...o });
        }
        break;
      case 'deslizar':
        if (quedan === 0 && !cancelado) this.empezarInercia();
        break;
      case 'dos':
        if (quedan === 0 && !this.movido && !cancelado && dura < 450 && this.maxDedos === 2) {
          const m = this.medio0;
          const o = this.a.modo() === 'tocar' ? this.aPC(m) : {};
          this.conMods({ t: 'clic', b: 'der', ...o });
          this.a.marca('derecho', m.x, m.y);
        }
        break;
      case 'desplazar2':
        if (quedan === 0 && !cancelado) this.empezarInercia();
        break;
      case 'tres':
        if (quedan === 0 && !this.movido && !cancelado && dura < 500) this.a.tresDedos();
        break;
    }
    if (quedan === 0) {
      this.gesto = 'nada';
      this.maxDedos = 0;
    } else if (this.gesto !== 'arrastre' && this.gesto !== 'dos' && this.gesto !== 'tres') {
      this.gesto = 'fin';             // quedan dedos de un gesto ya terminado: no hacen nada
    }
  }

  private perdido(e: PointerEvent) {
    if (e.pointerType === 'touch' && this.toques.has(e.pointerId)) this.arriba(e, true);
  }

  private cancelarMantener() {
    if (this.temporizador) {
      clearTimeout(this.temporizador);
      this.temporizador = null;
    }
  }

  private alMantener() {
    this.temporizador = null;
    if (this.gesto !== 'uno' || this.toques.size !== 1) return;
    this.gesto = 'mantener';
    this.a.vibrar(14);
    this.a.marca('mantener', this.origen.x, this.origen.y);
  }

  private toque() {
    const p = this.origen;
    const ahora = performance.now();
    let pc = this.origenPC;
    const ant = this.toqueAnterior;
    // doble toque: el 2.º clic en el mismo punto exacto, si no Windows no lo ve como doble clic
    if (ahora - ant.t < DOBLE_MS && Math.hypot(p.x - ant.x, p.y - ant.y) < DOBLE_PX) pc = { x: ant.px, y: ant.py };
    this.toqueAnterior = { t: ahora, x: p.x, y: p.y, px: pc.x, py: pc.y };
    if (this.a.modo() === 'tocar') this.conMods({ t: 'clic', b: 'izq', x: pc.x, y: pc.y });
    else this.conMods({ t: 'clic', b: 'izq' });
    this.a.marca('toque', p.x, p.y);
  }

  // ------------------------------------------------------------ movimientos ----
  private velocidad(p: { x: number; y: number }, ahora: number) {
    const dt = Math.max(1, ahora - this.ultimo.t);
    const dx = p.x - this.ultimo.x;
    const dy = p.y - this.ultimo.y;
    this.vel = { x: this.vel.x * 0.6 + (dx / dt) * 0.4, y: this.vel.y * 0.6 + (dy / dt) * 0.4 };
    this.ultimo = { x: p.x, y: p.y, t: ahora };
    return { dx, dy, dt };
  }

  private deslizar(p: { x: number; y: number }, ahora: number) {
    const { dx, dy, dt } = this.velocidad(p, ahora);
    if (this.a.modo() === 'raton') {
      this.moverRelativo(dx, dy, dt);
      return;
    }
    const v = this.a.vista();
    if (v.escala > 1.01) this.a.ponerVista({ ...v, tx: v.tx + dx, ty: v.ty + dy });
    else this.desplazar(dx, dy);
  }

  private arrastrar(p: { x: number; y: number }, ahora: number) {
    const { dx, dy, dt } = this.velocidad(p, ahora);
    if (this.a.modo() === 'raton') {
      this.moverRelativo(dx, dy, dt);
      return;
    }
    const pc = this.aPC(p);
    this.a.mover(pc.x, pc.y);
  }

  /** Modo ratón: el dedo mueve el puntero como un touchpad (más rápido cuanto más rápido el dedo). */
  private moverRelativo(dx: number, dy: number, dt: number) {
    const b = this.a.base();
    const v = this.a.vista();
    const rapidez = Math.hypot(dx, dy) / dt;                        // px por ms
    const ganancia = 1 + 1.8 * Math.min(1, Math.max(0, (rapidez - 0.12) / 1.2));
    const c = this.a.cursor();
    const x = Math.min(1, Math.max(0, c.x + (dx * ganancia) / (b.w * v.escala)));
    const y = Math.min(1, Math.max(0, c.y + (dy * ganancia) / (b.h * v.escala)));
    this.a.moverCursorLocal(x, y);
    this.a.mover(x, y);
    if (v.escala > 1.01) this.seguirCursor({ x, y });
  }

  /** Con zoom en modo ratón: la vista sigue al puntero para que nunca se salga. */
  private seguirCursor(c: { x: number; y: number }) {
    const p = this.aArea(c);
    const r = this.a.area.getBoundingClientRect();
    const margen = Math.min(60, r.width * 0.12);
    const v = this.a.vista();
    let { tx, ty } = v;
    if (p.x < margen) tx += margen - p.x;
    if (p.x > r.width - margen) tx -= p.x - (r.width - margen);
    if (p.y < margen) ty += margen - p.y;
    if (p.y > r.height - margen) ty -= p.y - (r.height - margen);
    if (tx !== v.tx || ty !== v.ty) this.a.ponerVista({ ...v, tx, ty });
  }

  private dosDedos(ahora: number) {
    const [t1, t2] = [...this.toques.values()];
    if (!t1 || !t2) return;
    const dist = Math.hypot(t1.x - t2.x, t1.y - t2.y);
    const medio = { x: (t1.x + t2.x) / 2, y: (t1.y + t2.y) / 2 };
    if (this.gesto === 'dos') {
      if (Math.abs(dist / this.dist0 - 1) > 0.12) {
        this.gesto = 'pellizco';
        this.movido = true;
      } else if (Math.hypot(medio.x - this.medio0.x, medio.y - this.medio0.y) > HOLGURA * 1.4) {
        this.gesto = 'desplazar2';
        this.movido = true;
        this.ultimo = { ...medio, t: ahora };
      }
      return;
    }
    if (this.gesto === 'pellizco') {
      this.zoom(this.vista0.escala * (dist / this.dist0), this.medio0, this.vista0,
        { x: medio.x - this.medio0.x, y: medio.y - this.medio0.y });
      return;
    }
    const { dx, dy } = this.velocidad(medio, ahora);
    this.desplazar(dx, dy);
  }

  /** Desplazar con el dedo: el contenido sigue al dedo (como en el móvil). */
  private desplazar(dx: number, dy: number) {
    const b = this.a.base();
    const m = this.a.monitor();
    const f = Math.min(6, Math.max(1.2, (1.2 * m.ancho) / (b.w * this.a.vista().escala)));
    this.ruedaHacia(dy * f, -dx * f);
  }

  private ruedaHacia(dy: number, dx: number) {
    this.rueda.y += dy;
    this.rueda.x += dx;
    if (!this.ruedaTimer) this.ruedaTimer = setTimeout(() => this.soltarRueda(), 30);
  }

  private soltarRueda() {
    this.ruedaTimer = null;
    const dy = Math.trunc(this.rueda.y);
    const dx = Math.trunc(this.rueda.x);
    this.rueda.y -= dy;
    this.rueda.x -= dx;
    if (dy || dx) {
      const o: Record<string, unknown> = { t: 'rueda', dy, dx };
      this.a.entrada(o);
    }
  }

  private empezarInercia() {
    if (this.a.modo() !== 'tocar' && this.gesto !== 'desplazar2') return;
    if (this.gesto === 'deslizar' && this.a.vista().escala > 1.01) return;
    let { x: vx, y: vy } = this.vel;
    if (performance.now() - this.ultimo.t > 80 || Math.hypot(vx, vy) < 0.35) return;
    let antes = performance.now();
    const paso = () => {
      const ahora = performance.now();
      const dt = Math.min(40, ahora - antes);
      antes = ahora;
      const k = Math.pow(0.994, dt);
      vx *= k;
      vy *= k;
      this.desplazar(vx * dt, vy * dt);
      if (Math.hypot(vx, vy) > 0.04) this.inercia = requestAnimationFrame(paso);
      else this.inercia = 0;
    };
    this.inercia = requestAnimationFrame(paso);
  }

  private pararInercia() {
    if (this.inercia) cancelAnimationFrame(this.inercia);
    this.inercia = 0;
  }

  // ---------------------------------------------------------- ratón y lápiz ----
  private ratonAbajo(e: PointerEvent) {
    e.preventDefault();
    this.a.area.focus({ preventScroll: true });
    try {
      this.a.area.setPointerCapture(e.pointerId);
    } catch {
      /* nada */
    }
    const pc = this.aPC(this.local(e));
    const b = e.pointerType === 'pen' && e.button === 5 ? 1 : Math.min(2, Math.max(0, e.button));
    if (this.botonesRaton.size === 0) {
      // Mayús/Ctrl/Alt sujetos mientras se hace clic (Mayús+clic, Ctrl+clic…) y los de la barra
      const mods: Mod[] = [];
      if (e.shiftKey) mods.push('shift');
      if (e.ctrlKey) mods.push('ctrl');
      if (e.altKey) mods.push('alt');
      for (const m of this.a.modsPegados()) if (!mods.includes(m)) mods.push(m);
      this.modsRaton = mods;
      for (const m of mods) this.a.entrada({ t: 'tecla_abajo', tecla: m });
    }
    this.botonesRaton.add(b);
    this.a.entrada({ t: 'boton', b: BOTON[b], abajo: true, x: pc.x, y: pc.y });
  }

  private ratonMueve(e: PointerEvent) {
    const pc = this.aPC(this.local(e));
    this.a.mover(pc.x, pc.y);
  }

  private ratonArriba(e: PointerEvent) {
    const b = e.pointerType === 'pen' && e.button === 5 ? 1 : Math.min(2, Math.max(0, e.button));
    if (!this.botonesRaton.has(b)) return;
    const pc = this.aPC(this.local(e));
    this.botonesRaton.delete(b);
    this.a.entrada({ t: 'boton', b: BOTON[b], abajo: false, x: pc.x, y: pc.y });
    if (this.botonesRaton.size === 0) this.soltarModsRaton();
  }

  private soltarModsRaton() {
    for (const m of [...this.modsRaton].reverse()) this.a.entrada({ t: 'tecla_arriba', tecla: m });
    this.modsRaton = [];
  }

  private soltarRaton() {
    for (const b of this.botonesRaton) this.a.entrada({ t: 'boton', b: BOTON[b], abajo: false });
    this.botonesRaton.clear();
    this.soltarModsRaton();
  }

  private alRodar(e: WheelEvent) {
    e.preventDefault();
    const k = e.deltaMode === 1 ? 40 : e.deltaMode === 2 ? 800 : 1.2;
    if (e.ctrlKey) {
      // pellizco en el touchpad del portátil o Ctrl + rueda: zoom de la vista (no se manda al PC)
      const v = this.a.vista();
      this.zoom(v.escala * Math.exp((-e.deltaY * (e.deltaMode ? 40 : 1)) / 300), this.local(e));
      return;
    }
    const pc = this.aPC(this.local(e));
    if (this.botonesRaton.size === 0) this.a.mover(pc.x, pc.y);
    this.ruedaHacia(-e.deltaY * k, e.deltaX * k);
  }
}
