// Estado compartido de toda la interfaz + conexión en vivo con el PC (WebSocket /ws).
import { leerAlTerminar, leerEnVozAlta } from './voz.svelte';
import { api, alFallarAuth, conexion, ErrorApi, get, guardarToken, iniciarConexion, olvidarToken, patch, post, urlWs } from './api';
import { iniciarAndroid, llamarNativo } from './android';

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
/** Un móvil vinculado, visto desde «Manejar el móvil» (GET /api/espejo). */
export interface MovilEspejo {
  id: string; nombre: string; modelo: string; ultimo_uso: number;
  compartiendo: boolean;     // la app está compartiendo su pantalla con este PC ahora
  viendo: boolean;           // alguien lo tiene abierto en una ventana
  abierta: boolean;          // la app del móvil está abierta y conectada
  aviso: boolean;            // se le puede mandar un aviso para que acepte
  toques: boolean;           // la accesibilidad está activa: se puede tocar
  android: number; app: string; ancho: number; alto: number;
}
export interface PedidoEspejo { de: string; pc: string; cuando: number }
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
export type TipoCampo = { tipo: 'bool' | 'texto' | 'secreto' | 'servidor' | 'servidor_o_vacio' | 'carpeta' } | { tipo: 'opcion'; valores: string[] }
  | { tipo: 'entero' | 'real'; min: number; max: number };
export interface Config {
  valores: Record<string, Record<string, any>>;
  esquema: Record<string, Record<string, TipoCampo>>;
  solo_local: string[]; es_local: boolean; pin: string | null;
}
export interface Aviso { id: number; tipo: 'ok' | 'aviso' | 'error' | 'info'; titulo: string; texto?: string; ms: number }
export interface Actualizacion { buscando: boolean; ultima: number | null; nueva: string | null; error: string | null }

// ---- extras (2.0) ----
export interface AvisoPC {
  id: string; ts: number; tipo: 'tarea' | 'seguridad' | 'programada' | 'archivo' | 'pc' | 'minecraft'; titulo: string; texto: string;
  nivel: 'info' | 'ok' | 'aviso' | 'error'; envio?: string;
}
export type Accion =
  | { tipo: 'sistema'; id: string }
  | { tipo: 'atajo'; tecla: string; mods: string[] }
  | { tipo: 'texto'; texto: string; intro: boolean }
  | { tipo: 'abrir'; destino: string }
  | { tipo: 'tarea'; nombre: string }
  | { tipo: 'macro'; id: string };
export interface BotonRapido { id: string; nombre: string; icono: string; color: string; accion: Accion }
export interface AccionCatalogo { id: string; nombre: string; icono: string; grupo: 'sonido' | 'ventanas' | 'energia'; confirmar: boolean }
export interface Macro {
  id: string; nombre: string; creada: number; origen: 'pc' | 'remoto' | 'manual'; velocidad: number; repeticiones: number;
  duracion: number; n_pasos: number;
}
export interface MacroSonando { id: string; nombre: string; paso: number; total: number; rep: number; reps: number; velocidad: number; inicio: number }
export interface Grabacion {
  estado: 'cuenta' | 'grabando' | 'lista' | 'error'; donde?: 'pc' | 'remoto'; n?: number; tecla?: string;
  id?: string; pasos?: number; segundos?: number; error?: string; lleno?: boolean;
}
export type Cuando =
  | { tipo: 'una_vez'; fecha: string; hora: string }
  | { tipo: 'diario'; hora: string }
  | { tipo: 'semanal'; hora: string; dias: number[] }
  | { tipo: 'cada'; minutos: number; desde?: string; hasta?: string }
  | { tipo: 'al_iniciar' };
export type QueProgramado = { tipo: 'tarea'; nombre: string } | { tipo: 'macro'; id: string } | { tipo: 'accion'; accion: Accion };
export interface Programa {
  id: string; nombre: string; que: QueProgramado; cuando: Cuando; activo: boolean; avisar: boolean; recuperar: boolean;
  proxima: number | null; ultima: { ts: number; ok: boolean; texto: string } | null; creado: number;
  descripcion: string; que_texto: string; esperando: boolean;
}
export interface Envio { id: string; ts: number; nombre: string; tam: number; para: string; de: string }
export interface ArchivoCopiado { nombre: string; ruta: string; carpeta: boolean; tam: number }
export interface EntradaPortapapeles {
  id?: string; ts?: number; tipo: 'texto' | 'imagen' | 'archivos' | 'vacio'; texto?: string; recortado?: boolean;
  ancho?: number; alto?: number; url?: string; grande?: boolean; archivos?: ArchivoCopiado[]; origen?: string;
}

// ---- modo Jugador de Minecraft ----
export type FaseJugador = 'apagado' | 'instalando' | 'arrancando' | 'conectando' | 'jugando' | 'parando' | 'error';
export interface StatsJugador { partidas: number; victorias: number; derrotas: number; kills: number; finales: number; camas: number; muertes: number }
export interface BotJugador {
  conectado: boolean; accion: string | null; pausado: boolean; parar_tras_partida: boolean; partidas: number;
  usuario: string | null; version: string | null; salud: number | null; comida: number | null; en_mano: string | null;
  inventario: Record<string, number>; cerca: { nombre: string; distancia: number }[]; estilo: string | null;
  tarea: string | null; cama_viva: boolean | null; equipo: string | null; fase_juego: string | null; juego: string | null;
  segundos: number | null; vivos: number | null; stats: Partial<StatsJugador>;
}
export interface EstadoJugador {
  fase: FaseJugador; error: string | null; activo: boolean; inicio: number | null; servidor: string;
  codigo_ms: { url: string; codigo: string; hasta: number } | null; estilo_partida: string | null;
  bot: BotJugador | null; stats: StatsJugador; estilos: Record<string, [number, number]>;
  ultimas: { ts: number; resultado: string; estilo: string | null; duracion: number; kills: number; finales: number; camas: number; muertes: number }[];
}
export interface EventoJugador { id: number; t: number; tipo: string; texto?: string; [k: string]: any }

export type Fase = 'cargando' | 'entrar' | 'pin' | 'lista' | 'sin_conexion' | 'remoto_off' | 'local_caducado';

const MAX_LINEAS = 1500;
function leerNumero(clave: string): number {
  try {
    return Number(localStorage.getItem(clave)) || 0;
  } catch {
    return 0;
  }
}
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
  moviles = $state<MovilEspejo[]>([]);       // los móviles que se pueden manejar desde aquí
  pedidoEspejo = $state<PedidoEspejo | null>(null);   // (en el móvil) el PC pide ver y manejar este móvil
  seguridad = $state<EventoSeguridad[] | null>(null);   // actividad reciente (se carga al abrir Dispositivos)
  actualizacion = $state<Actualizacion | null>(null);
  ultimoFin = $state<FinTarea | null>(null);
  avisos = $state<Aviso[]>([]);
  // extras
  notificaciones = $state<AvisoPC[]>([]);
  vistoHasta = $state(leerNumero('pilotopc.avisos.visto'));
  centroAvisos = $state(false);
  jugador = $state<EstadoJugador | null>(null);
  jugadorEventos = $state.raw<EventoJugador[]>([]);
  botones = $state<BotonRapido[]>([]);
  catalogo = $state<AccionCatalogo[]>([]);
  macros = $state<Macro[]>([]);
  macroSonando = $state<MacroSonando | null>(null);
  grabacion = $state<Grabacion | null>(null);
  programas = $state<Programa[]>([]);
  envios = $state<Envio[]>([]);
  copiadoEnPC = $state<EntradaPortapapeles | null>(null);     // lo último que se copió en el PC (para el chip del móvil)
  versionArchivos = $state(0);                                // sube cuando cambia algo en las carpetas del PC
  hojaPortapapeles = $state(false);
  ahora = $state(Date.now() / 1000);
  desfase = 0;                 // reloj del PC − reloj de aquí (para el cronómetro de la tarea)

  esLocal = $derived(this.quien?.tipo === 'local');
  sinLeer = $derived(this.notificaciones.filter((a) => a.ts > this.vistoHasta).length);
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
    navigator.serviceWorker?.addEventListener('message', (e) => {
      if (e.data?.t === 'ver-avisos') this.verAvisos();
    });
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible' && this.fase === 'lista' && !this.conectado) this.conectarWs(true);
    });
  }

  // ------------------------------------------------------------------ arranque ----
  async iniciar() {
    iniciarConexion();
    iniciarAndroid(() => this.verAvisos());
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
    if (conexion.android && (e.estado === 401 || e.codigo === 'remoto_off')) {
      // En la app: la parte nativa mira qué pasa (¿desvinculado? ¿acceso apagado?) y lo explica en su lanzador.
      this.cerrarWs();
      this.fase = e.codigo === 'remoto_off' ? 'remoto_off' : 'sin_conexion';
      llamarNativo('llaveRechazada');
      this.programarReintentoSesion();
      return;
    }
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
    await Promise.allSettled([this.cargarConfig(), this.cargarSistema(), this.cargarTareas(), this.cargarDispositivos(),
      this.cargarNotificaciones(), this.cargarBotones(), this.cargarMacros(), this.cargarProgramas(), this.cargarEnvios()]);
  }
  async cargarNotificaciones() { this.notificaciones = (await get<{ avisos: AvisoPC[] }>('/api/avisos')).avisos; }
  async cargarBotones() {
    const r = await get<{ botones: BotonRapido[]; catalogo: AccionCatalogo[] }>('/api/botones');
    this.botones = r.botones;
    this.catalogo = r.catalogo;
  }
  async cargarMacros() {
    const r = await get<{ macros: Macro[]; sonando: MacroSonando | null }>('/api/macros');
    this.macros = r.macros;
    this.macroSonando = r.sonando;
  }
  async cargarJugador() {
    const { eventos, ...e } = await get<EstadoJugador & { eventos: EventoJugador[] }>('/api/jugador');
    this.jugador = e;
    this.jugadorEventos = eventos;
  }
  async cargarProgramas() { this.programas = (await get<{ programas: Programa[] }>('/api/programas')).programas; }
  async cargarEnvios() { this.envios = (await get<{ envios: Envio[] }>('/api/archivos/envios')).envios; }

  /** Abre o cierra el centro de avisos (al abrirlo, todo queda leído). */
  verAvisos(abrir = true) {
    this.centroAvisos = abrir;
    if (abrir) this.marcarLeidos();
  }
  marcarLeidos() {
    const ultimo = Math.max(this.vistoHasta, ...this.notificaciones.map((a) => a.ts));
    this.vistoHasta = ultimo;
    try {
      localStorage.setItem('pilotopc.avisos.visto', String(ultimo));
    } catch { /* nada */ }
  }
  async cargarConfig() { this.config = await get<Config>('/api/config'); }
  async cargarSistema() {
    this.sistema = await get<Sistema>('/api/sistema');
    if (this.sistema.actualizacion && !this.actualizacion) this.actualizacion = this.sistema.actualizacion;
  }
  async cargarTareas() { this.tareas = (await get<{ tareas: Tarea[] }>('/api/tareas')).tareas; }
  async cargarMoviles() { this.moviles = (await get<{ moviles: MovilEspejo[] }>('/api/espejo')).moviles; }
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
          if (leerAlTerminar() && document.visibilityState === 'visible') {
            leerEnVozAlta((f.ok ? '' : 'No lo terminé. ') + (f.resumen || (f.ok ? 'Hecho.' : '')));
          }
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
      case 'espejo':
        this.moviles = ev.moviles ?? [];
        break;
      case 'espejo_pedido':
        this.pedidoEspejo = { de: String(ev.de ?? 'El PC'), pc: String(ev.pc ?? ''), cuando: Date.now() };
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
      case 'notificacion':
        this.alNotificar(ev.aviso as AvisoPC, !!ev.silencioso);
        break;
      case 'notificaciones':
        this.cargarNotificaciones().catch(() => {});
        break;
      case 'botones':
        this.cargarBotones().catch(() => {});
        break;
      case 'macros':
        this.cargarMacros().catch(() => {});
        break;
      case 'macro':
        if (ev.estado === 'sonando') {
          const { t: _t, estado: _e, ...m } = ev;
          this.macroSonando = m as MacroSonando;
        } else {
          this.macroSonando = null;
          if (ev.estado === 'fin' && !ev.detenida && ev.ok === false) this.avisar('aviso', 'La macro se cortó', ev.error || ev.nombre);
        }
        break;
      case 'grabacion': {
        const { t: _t, ...g } = ev;
        this.grabacion = g as Grabacion;
        break;
      }
      case 'programas':
        this.cargarProgramas().catch(() => {});
        break;
      case 'archivos':
        this.versionArchivos++;
        break;
      case 'envio':
        this.envios = [ev.envio as Envio, ...this.envios.filter((e) => e.id !== ev.envio.id)];
        break;
      case 'envio_quitado':
        this.envios = this.envios.filter((e) => e.id !== ev.id);
        break;
      case 'portapapeles':
        this.copiadoEnPC = ev.entrada as EntradaPortapapeles;
        break;
      case 'jugador': {
        const { t: _t, ...j } = ev;
        if (j.fase === 'arrancando' && this.jugador?.fase !== 'arrancando') this.jugadorEventos = [];   // bot nuevo: su lista empieza de cero
        this.jugador = j as EstadoJugador;
        break;
      }
      case 'jugador_evento':
        this.jugadorEventos = [...this.jugadorEventos.slice(-199), ev.evento as EventoJugador];
        break;
      case 'pong':
        break;
    }
  }

  // ------------------------------------------------- avisos del PC (campana) ----
  private alNotificar(a: AvisoPC, silencioso: boolean) {
    this.notificaciones = [a, ...this.notificaciones.filter((x) => x.id !== a.id)].slice(0, 100);
    if (this.centroAvisos) this.marcarLeidos();
    if (silencioso) return;
    const oculta = document.visibilityState !== 'visible';
    // en segundo plano: notificación del sistema (en la app Android las pone ella misma, sin repetirlas)
    if (oculta && !conexion.android) this.notificarSistema(a);
    if (!oculta) this.avisar(a.nivel === 'error' ? 'error' : a.nivel === 'aviso' ? 'aviso' : a.nivel === 'ok' ? 'ok' : 'info', a.titulo, a.texto, 6000);
  }

  private async notificarSistema(a: AvisoPC) {
    if (typeof Notification === 'undefined' || Notification.permission !== 'granted') return;
    const opciones: NotificationOptions = { body: a.texto, tag: 'pilotopc-' + a.id, icon: './icono.png' };
    try {
      const reg = await navigator.serviceWorker?.getRegistration();
      if (reg) {
        await reg.showNotification(a.titulo, opciones);       // Chrome en Android solo deja así
        return;
      }
    } catch { /* sigue abajo */ }
    try {
      const n = new Notification(a.titulo, opciones);
      n.onclick = () => {
        window.focus();
        this.verAvisos();
        n.close();
      };
    } catch { /* nada */ }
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
