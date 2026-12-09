// Estado compartido de toda la interfaz + conexión en vivo con el PC (WebSocket /ws).
import { api, alFallarAuth, conexion, ErrorApi, get, guardarToken, iniciarConexion, olvidarToken, patch, post, urlWs } from './api';

export type Nivel = 'info' | 'titulo' | 'accion' | 'pensamiento' | 'nota' | 'resultado' | 'aviso' | 'error';
export interface Linea { id: number; hora: string; nivel: Nivel | string; texto: string }
export interface Progreso {
  repeticion?: number; total?: number; escuchando?: boolean;
  paso?: number; max?: number; fase?: 'mirando' | 'pensando' | 'actuando';
  accion?: string; pensamiento?: string; ts?: number;
}
export interface EstadoModelo {
  ok: boolean | null; texto: string; descargando: boolean; nombre?: string;
  progreso?: { modelo: string; pct: number; gb: number } | null;
}
export interface Trabajo { modo: Modo; instruccion: string; origen: string; repeticiones: number; inicio: number }
export interface EstadoPC {
  ocupado: boolean; trabajo: Trabajo | null; modelo: EstadoModelo; diagnosticando: boolean;
  bloqueo: string | null; ultimo_resultado: string; ultimo_exito: boolean | null; progreso: Progreso | null;
}
export interface Quien { tipo: 'local' | 'movil' | 'navegador'; id: string; nombre: string; pin_pendiente: boolean }
export type Modo = 'escritorio' | 'navegador' | 'minecraft';
export interface Tarea {
  nombre: string; modo: Modo; instruccion: string; repeticiones: number; intervalo: number; max_pasos: number;
  url_inicial?: string;
}
export interface Dispositivo {
  id: string; tipo: 'movil' | 'navegador'; nombre: string; modelo: string; creado: number; ultimo_uso: number;
  ultima_ip: string; temporal?: boolean;
}
export interface Tunel {
  activo: boolean; url: string | null; estado: string; error?: string | null;
  fase: 'apagado' | 'preparando' | 'descargando' | 'conectando' | 'disponible' | 'reconectando' | 'error';
  progreso: number | null; desde: number; verificado: number | null; lanzador: string;
}
export interface EventoSeguridad {
  ts: number; tipo: 'vinculado' | 'desvinculado' | 'bloqueo' | 'conexion' | 'remoto' | string; texto: string;
  ip?: string; via?: 'tunel' | 'wifi' | 'local'; dispositivo?: string; por?: string;
}
export interface FinTarea {
  modo: Modo; instruccion: string; ok: boolean | null; resumen: string; detenido: boolean; segundos: number;
  archivo: string | null; cuando: number;
}
export interface Sistema {
  version: string; nombre: string; pc: string; puerto: number; remoto: boolean; lan: string[]; ips: string[];
  tunel: Tunel | null;
  monitores: { n: number; ancho: number; alto: number }[]; python: string; so: string; es_windows: boolean;
  app_android: { versionCode: number; versionName: string } | null;
  actualizacion: Actualizacion | null;
}
export type TipoCampo = { tipo: 'bool' | 'texto' | 'secreto' } | { tipo: 'opcion'; valores: string[] }
  | { tipo: 'entero' | 'real'; min: number; max: number };
export interface Config {
  valores: Record<string, Record<string, any>>;
  esquema: Record<string, Record<string, TipoCampo>>;
  solo_local: string[]; es_local: boolean; pin: string | null;
}
export interface Aviso { id: number; tipo: 'ok' | 'aviso' | 'error' | 'info'; titulo: string; texto?: string; ms: number }
export interface Actualizacion { buscando: boolean; ultima: number | null; nueva: string | null; error: string | null }

export type Fase = 'cargando' | 'entrar' | 'pin' | 'lista' | 'sin_conexion' | 'remoto_off' | 'local_caducado';

const MAX_LINEAS = 1500;
const ESTADO_VACIO: EstadoPC = {
  ocupado: false, trabajo: null, modelo: { ok: null, texto: 'Comprobando…', descargando: false },
  diagnosticando: false, bloqueo: null, ultimo_resultado: '', ultimo_exito: null, progreso: null,
};

class Tienda {
  fase = $state<Fase>('cargando');
  conectado = $state(false);
  quien = $state<Quien | null>(null);
  pc = $state<{ id: string; nombre: string } | null>(null);
  version = $state('');
  estado = $state<EstadoPC>({ ...ESTADO_VACIO });
  registro = $state.raw<Linea[]>([]);
  config = $state<Config | null>(null);
  sistema = $state<Sistema | null>(null);
  tareas = $state<Tarea[]>([]);
  dispositivos = $state<Dispositivo[]>([]);
  conexiones = $state(0);
  viendo = $state<string[]>([]);            // quién está viendo la pantalla de este PC ahora mismo
  seguridad = $state<EventoSeguridad[] | null>(null);   // actividad reciente (se carga al abrir Dispositivos)
  actualizacion = $state<Actualizacion | null>(null);
  ultimoFin = $state<FinTarea | null>(null);
  avisos = $state<Aviso[]>([]);
  ahora = $state(Date.now() / 1000);
  desfase = 0;                 // reloj del PC − reloj de aquí (para el cronómetro de la tarea)

  esLocal = $derived(this.quien?.tipo === 'local');
  ocupado = $derived(this.estado.ocupado);

  private ws: WebSocket | null = null;
  private reintento = 0;
  private temporizador: ReturnType<typeof setTimeout> | null = null;
  private pendientes: Linea[] = [];
  private pintando = false;
  private idAviso = 0;
  private arranque = '';

  constructor() {
    setInterval(() => (this.ahora = Date.now() / 1000), 1000);
    alFallarAuth((e) => this.alFallarAuth(e));
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible' && this.fase === 'lista' && !this.conectado) this.conectarWs(true);
    });
  }

  // ------------------------------------------------------------------ arranque ----
  async iniciar() {
    iniciarConexion();
    if (conexion.tipo === 'ninguno') {
      this.fase = 'entrar';
      return;
    }
    await this.comprobarSesion();
  }

  async comprobarSesion() {
    try {
      const s = await get<{ quien: Quien; pc: { id: string; nombre: string }; version: string; arranque: string }>('/api/sesion');
      this.quien = s.quien;
      this.pc = s.pc;
      this.version = s.version;
      this.reintento = 0;
      if (s.quien.pin_pendiente) {
        this.fase = 'pin';
        return;
      }
      this.fase = 'lista';
      this.conectarWs(true);
      this.cargarTodo();
    } catch (e) {
      const err = e as ErrorApi;
      if (err.estado === 0) {
        this.fase = 'sin_conexion';
        this.programarReintentoSesion();
      }
      // los 401/403 los resuelve alFallarAuth
    }
  }

  private programarReintentoSesion() {
    if (this.temporizador) clearTimeout(this.temporizador);
    const espera = Math.min(10000, 1000 * 2 ** Math.min(this.reintento++, 4));
    this.temporizador = setTimeout(() => this.comprobarSesion(), espera);
  }

  private alFallarAuth(e: ErrorApi) {
    if (e.codigo === 'remoto_off') {
      this.fase = 'remoto_off';
      this.cerrarWs();
      this.programarReintentoSesion();
    } else if (e.codigo === 'pin') {
      this.fase = 'pin';
      this.cerrarWs();
    } else if (e.estado === 401) {
      this.cerrarWs();
      if (conexion.tipo === 'local') {
        this.fase = 'local_caducado';
      } else {
        olvidarToken();
        this.fase = 'entrar';
      }
    }
  }

  /** Navegador de otro PC: canjea el código (QR o «XXXX-XXXX») por una llave propia. */
  async vincular(codigo: string, nombre: string, recordar = true): Promise<string | null> {
    try {
      const r = await post<{ token: string; pc: { id: string; nombre: string } }>('/api/vincular', {
        codigo: codigo.trim(), nombre: nombre.trim() || 'Navegador', modelo: navigator.userAgent.slice(0, 120), recordar,
      });
      guardarToken(r.token, recordar);
      this.pc = r.pc;
      await this.comprobarSesion();
      return null;
    } catch (e) {
      return (e as ErrorApi).message;
    }
  }

  /** 2.º factor de los navegadores: el PIN de 6 cifras que se ve en el PC. */
  async enviarPin(pin: string): Promise<string | null> {
    try {
      await post('/api/sesion/pin', { pin });
      await this.comprobarSesion();
      return null;
    } catch (e) {
      const err = e as ErrorApi;
      if (err.codigo === 'pin' || err.estado === 401) return (err.datos?.error as string) || 'PIN incorrecto';
      return err.message;
    }
  }

  /** Cambia un ajuste en el PC. Devuelve el error (en español) o null si fue bien. */
  async cambiarAjuste(seccion: string, clave: string, valor: unknown): Promise<string | null> {
    const id = `${seccion}.${clave}`;
    try {
      const r = await patch<{ valores: Config['valores']; errores: Record<string, string> }>('/api/config', { [seccion]: { [clave]: valor } });
      if (this.config) this.config.valores = r.valores;
      return r.errores?.[id] ?? null;
    } catch (e) {
      const err = e as ErrorApi;
      return ((err.datos?.errores as Record<string, string> | undefined)?.[id]) ?? err.message;
    }
  }

  /** Olvidar este dispositivo: se desvincula en el PC (si se puede) y se borra la llave aquí.
   *  Si se entró desde el lanzador web, se vuelve a él para que también la olvide. */
  async salirDeEsteDispositivo() {
    this.cerrarWs();
    if (conexion.tipo === 'dispositivo') await post('/api/sesion/salir', {}).catch(() => {});
    olvidarToken();
    this.quien = null;
    this.fase = 'entrar';
    if (conexion.lanzador && !conexion.android) {
      const destino = conexion.lanzador.split('#')[0] + '#olvidar';
      setTimeout(() => location.assign(destino), 250);
    }
  }

  async cargarTodo() {
    await Promise.allSettled([this.cargarConfig(), this.cargarSistema(), this.cargarTareas(), this.cargarDispositivos()]);
  }
  async cargarConfig() { this.config = await get<Config>('/api/config'); }
  async cargarSistema() {
    this.sistema = await get<Sistema>('/api/sistema');
    if (this.sistema.actualizacion && !this.actualizacion) this.actualizacion = this.sistema.actualizacion;
  }
  async cargarTareas() { this.tareas = (await get<{ tareas: Tarea[] }>('/api/tareas')).tareas; }
  async cargarDispositivos() { this.dispositivos = (await get<{ dispositivos: Dispositivo[] }>('/api/dispositivos')).dispositivos; }
  async cargarSeguridad() { this.seguridad = (await get<{ eventos: EventoSeguridad[] }>('/api/seguridad')).eventos; }

  // ------------------------------------------------------------ WebSocket ----
  private cerrarWs() {
    if (this.ws) {
      this.ws.onclose = null;
      try { this.ws.close(); } catch { /* nada */ }
      this.ws = null;
    }
    this.conectado = false;
  }

  conectarWs(ya = false) {
    if (this.temporizador) clearTimeout(this.temporizador);
    const abrir = () => {
      this.cerrarWs();
      let ws: WebSocket;
      try {
        ws = new WebSocket(urlWs());
      } catch {
        this.reconectar();
        return;
      }
      this.ws = ws;
      ws.onopen = () => ws.send(JSON.stringify({ t: 'auth', token: conexion.token }));
      ws.onmessage = (m) => {
        try {
          this.evento(JSON.parse(m.data));
        } catch (err) {
          console.error(err);
        }
      };
      ws.onclose = (ev) => {
        this.conectado = false;
        this.ws = null;
        if (ev.code === 4401 || ev.code === 4403) {
          this.comprobarSesion();          // ¿revocado, PIN, acceso remoto apagado?
          return;
        }
        this.reconectar();
      };
    };
    if (ya) abrir();
    else this.temporizador = setTimeout(abrir, 0);
  }

  private reconectar() {
    if (this.fase !== 'lista') return;
    const espera = Math.min(8000, 600 * 2 ** Math.min(this.reintento++, 4));
    this.temporizador = setTimeout(() => this.conectarWs(true), espera);
  }

  private evento(ev: any) {
    switch (ev.t) {
      case 'hola': {
        this.reintento = 0;
        this.conectado = true;
        if (this.version && ev.version && ev.version !== this.version) {
          location.reload();             // el PC se actualizó: cargar la interfaz nueva
          return;
        }
        this.version = ev.version;
        this.quien = ev.quien;
        this.estado = { ...ESTADO_VACIO, ...ev.estado };
        this.pendientes = [];
        this.registro = (ev.registro as Linea[]).slice(-MAX_LINEAS);
        if (this.arranque && ev.arranque !== this.arranque) this.cargarTodo();
        this.arranque = ev.arranque;
        this.viendo = ev.viendo ?? [];
        get<{ ts: number }>('/api/tiempo').then((r) => (this.desfase = r.ts - Date.now() / 1000)).catch(() => {});
        break;
      }
      case 'linea':
        this.pendientes.push(ev as Linea);
        if (!this.pintando) {
          this.pintando = true;
          requestAnimationFrame(() => {
            this.pintando = false;
            const nuevas = this.pendientes;
            this.pendientes = [];
            const todo = this.registro.concat(nuevas);
            this.registro = todo.length > MAX_LINEAS ? todo.slice(-MAX_LINEAS) : todo;
          });
        }
        break;
      case 'estado': {
        const { t: _t, ...resto } = ev;
        this.estado = { ...this.estado, ...resto };
        break;
      }
      case 'paso':
        if (this.estado.ocupado) {
          const { t: _t, ...p } = ev;
          this.estado.progreso = p;
        }
        break;
      case 'modelo': {
        const { t: _t, ...m } = ev;
        this.estado.modelo = { ...this.estado.modelo, ...m };
        break;
      }
      case 'fin_tarea': {
        const { t: _t, ...f } = ev;
        this.ultimoFin = { ...f, cuando: Date.now() };
        if (!f.detenido) {
          this.avisar(f.ok ? 'ok' : 'aviso', f.ok ? 'Tarea terminada' : 'La tarea no se completó',
            f.resumen || f.instruccion, 6000);
        }
        break;
      }
      case 'config':
        this.cargarConfig().catch(() => {});
        this.cargarSistema().catch(() => {});
        break;
      case 'sistema':
        this.cargarSistema().catch(() => {});
        break;
      case 'tunel': {
        const { t: _t, ...tun } = ev;
        if (this.sistema) this.sistema.tunel = tun as Tunel;
        break;
      }
      case 'seguridad':
        if (this.seguridad) this.seguridad = [ev.evento as EventoSeguridad, ...this.seguridad].slice(0, 60);
        break;
      case 'tareas':
        this.cargarTareas().catch(() => {});
        break;
      case 'dispositivos':
        this.cargarDispositivos().catch(() => {});
        break;
      case 'conexiones':
        this.conexiones = ev.n;
        break;
      case 'pantalla':
        this.viendo = ev.viendo ?? [];
        break;
      case 'actualizacion': {
        const { t: _t, ...a } = ev;
        this.actualizacion = a;
        break;
      }
      case 'actualizado':
        this.avisar('ok', `PilotoPC ${ev.version}`, 'Se ha actualizado a la versión nueva.', 8000);
        break;
      case 'aviso':
        this.avisar(ev.nivel || 'info', ev.titulo || 'PilotoPC', ev.texto);
        break;
      case 'resync':
        get<{ lineas: Linea[] }>('/api/registro').then((r) => (this.registro = r.lineas.slice(-MAX_LINEAS))).catch(() => {});
        get<EstadoPC>('/api/estado').then((e) => (this.estado = { ...ESTADO_VACIO, ...e })).catch(() => {});
        break;
      case 'pong':
        break;
    }
  }

  // --------------------------------------------------------------- avisos ----
  avisar(tipo: Aviso['tipo'], titulo: string, texto?: string, ms = 4000) {
    const id = ++this.idAviso;
    this.avisos = [...this.avisos.slice(-3), { id, tipo, titulo, texto, ms }];
    if (ms > 0) setTimeout(() => this.quitarAviso(id), ms);
  }
  quitarAviso(id: number) {
    this.avisos = this.avisos.filter((a) => a.id !== id);
  }

  /** Llama a la API y, si falla, lo cuenta con un aviso. Devuelve null si falló. */
  async hacer<T = any>(metodo: string, ruta: string, cuerpo?: unknown, exito?: string): Promise<T | null> {
    try {
      const r = await api<T>(metodo, ruta, cuerpo);
      if (exito) this.avisar('ok', exito);
      return r;
    } catch (e) {
      const err = e as ErrorApi;
      if (err.estado !== 401) this.avisar('error', err.message);
      return null;
    }
  }

  // ------------------------------------------------------------ utilidades ----
  get segundosTarea(): number {
    const ini = this.estado.trabajo?.inicio;
    return ini ? Math.max(0, Math.round(this.ahora + this.desfase - ini)) : 0;
  }
}

export const tienda = new Tienda();
