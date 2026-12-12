// Textos de la interfaz: nombres y explicaciones de cada ajuste (nada de nombres técnicos a la vista).
import type { Component } from 'svelte';
import { Monitor, Globe, Pickaxe, Brain, MousePointer2, Bot, Smartphone, RefreshCw, SlidersHorizontal, Cast, Bell, FolderOpen } from '@lucide/svelte';
import type { Modo } from './tienda.svelte';

export const MODOS: { valor: Modo; etiqueta: string; icono: Component; ejemplo: string; descripcion: string }[] = [
  {
    valor: 'escritorio', etiqueta: 'Escritorio', icono: Monitor,
    ejemplo: 'Abre la calculadora y calcula el 15 % de 240',
    descripcion: 'Mira tu pantalla y usa el ratón y el teclado como tú.',
  },
  {
    valor: 'navegador', etiqueta: 'Navegador', icono: Globe,
    ejemplo: 'Busca el tiempo en Barcelona y anótalo',
    descripcion: 'Abre su propio navegador y hace lo que le pidas en internet.',
  },
  {
    valor: 'minecraft', etiqueta: 'Minecraft', icono: Pickaxe,
    ejemplo: 'Trae 10 troncos de roble y ponlos en el cofre',
    descripcion: 'Un bot entra en tu mundo (o juega mirando la pantalla).',
  },
];

export const NOMBRE_MODO: Record<string, string> = { escritorio: 'Escritorio', navegador: 'Navegador', minecraft: 'Minecraft' };

export interface InfoCampo { etiqueta: string; ayuda?: string; opciones?: Record<string, string>; sufijo?: string; avanzado?: boolean; marcador?: string }

export const CAMPOS: Record<string, InfoCampo> = {
  // IA
  'llm.modelo': { etiqueta: 'Modelo principal', ayuda: 'El que mira la pantalla (necesita visión). Recomendado: qwen3-vl:8b-instruct.' },
  'llm.modelo_texto': { etiqueta: 'Modelo rápido (opcional)', ayuda: 'Para el navegador y Minecraft, que no necesitan ver. Vacío = el mismo.' },
  'llm.contexto': { etiqueta: 'Memoria de trabajo', ayuda: 'Cuánto texto puede tener en cuenta. Menos = más rápido y cabe mejor en la gráfica.', sufijo: 'tokens' },
  'llm.temperatura': { etiqueta: 'Creatividad', ayuda: 'Bajo = más preciso y repetible. Recomendado 0,2.' },
  'llm.tiempo_max': { etiqueta: 'Tiempo máximo por respuesta', sufijo: 's' },
  'llm.pensar': { etiqueta: 'Razonar antes de responder', ayuda: 'Solo para modelos «thinking». Mucho más lento.' },
  'llm.motor_integrado': { etiqueta: 'Motor de IA integrado', ayuda: 'PilotoPC enciende Ollama escondido (sin icono ni ventana) y lo apaga al salir.' },
  'llm.coordenadas': {
    etiqueta: 'Coordenadas del ratón', ayuda: 'Cómo entiende el modelo las posiciones. «Automático» acierta casi siempre.',
    opciones: { auto: 'Automático', norm1000: 'Escala 0–1000', pixel: 'Píxeles' }, avanzado: true,
  },
  'llm.backend': { etiqueta: 'Tipo de servidor', opciones: { ollama: 'Ollama', openai: 'Compatible OpenAI' }, avanzado: true },
  'llm.url': { etiqueta: 'Dirección del servidor de IA', avanzado: true },
  'llm.api_key': { etiqueta: 'Clave API', ayuda: 'Solo para servidores que la piden.', avanzado: true },
  // Escritorio
  'escritorio.monitor': { etiqueta: 'Pantalla que mira', ayuda: '1 = la principal.' },
  'escritorio.ancho_captura': { etiqueta: 'Resolución de lo que ve', ayuda: 'Más = ve mejor los detalles pero va más lento.', sufijo: 'px' },
  'escritorio.retardo': { etiqueta: 'Espera tras cada acción', sufijo: 's' },
  'escritorio.cuadricula': { etiqueta: 'Cuadrícula de ayuda', ayuda: 'Dibuja coordenadas sobre la captura (ayuda a modelos pequeños).' },
  'escritorio.guardar_capturas': { etiqueta: 'Guardar lo que ve', ayuda: 'En registros/capturas, para revisar qué pasó.' },
  'escritorio.minimizar_ventana': { etiqueta: 'Apartar PilotoPC durante la tarea', ayuda: 'Para que la ventana no tape lo que tiene que ver.' },
  'escritorio.modo_juego': { etiqueta: 'Modo juego', ayuda: 'Teclas y ratón a bajo nivel, para juegos que ignoran los normales.' },
  'escritorio.max_pasos': { etiqueta: 'Pasos máximos', ayuda: 'Por si se atasca: se para al llegar aquí.' },
  // Navegador
  'navegador.canal': { etiqueta: 'Navegador', opciones: { chromium: 'Chromium (incluido)', chrome: 'Google Chrome', msedge: 'Microsoft Edge' } },
  'navegador.oculto': { etiqueta: 'Trabajar sin ventana', ayuda: 'El navegador no se ve mientras trabaja.' },
  'navegador.cerrar_cookies': { etiqueta: 'Cerrar avisos de cookies', ayuda: 'Elige «Rechazar todo» si existe.' },
  'navegador.perfil_persistente': { etiqueta: 'Recordar sesiones', ayuda: 'Mantiene cookies y cuentas iniciadas entre tareas.' },
  'navegador.usar_captura': { etiqueta: 'Mirar también la página', ayuda: 'Envía una captura además del texto (más lento, a veces más preciso).' },
  'navegador.url_inicial': { etiqueta: 'Página inicial', ayuda: 'Vacío = la elige según lo que pidas.' },
  'navegador.mantener_abierto': { etiqueta: 'Dejarlo abierto al terminar', ayuda: 'Hasta que pulses Detener.' },
  'navegador.max_pasos': { etiqueta: 'Pasos máximos' },
  // Minecraft
  'minecraft.submodo': { etiqueta: 'Forma de jugar', opciones: { bot: 'Bot en el mundo', pantalla: 'Mirando la pantalla' } },
  'minecraft.host': { etiqueta: 'Servidor', ayuda: '«localhost» si el mundo está abierto en este PC.' },
  'minecraft.puerto': { etiqueta: 'Puerto' },
  'minecraft.usuario': { etiqueta: 'Nombre del bot' },
  'minecraft.auth': { etiqueta: 'Cuenta del bot', opciones: { offline: 'Sin cuenta (LAN)', microsoft: 'Microsoft' } },
  'minecraft.version': { etiqueta: 'Versión del juego', ayuda: '«auto» la detecta sola.' },
  'minecraft.dueno': { etiqueta: 'Tu nombre en el juego', ayuda: 'El bot solo obedece a ese jugador.' },
  'minecraft.prefijo': { etiqueta: 'Palabra para hablarle', ayuda: 'En el chat: «bot trae 10 troncos».' },
  'minecraft.escuchar_chat': { etiqueta: 'Obedecer órdenes del chat' },
  'minecraft.reconectar': { etiqueta: 'Reconectar si se cae' },
  'minecraft.max_pasos': { etiqueta: 'Pasos máximos' },
  // Remoto
  'remoto.activo': { etiqueta: 'Acceso desde el móvil', ayuda: 'Deja que tus dispositivos vinculados usen PilotoPC.' },
  'remoto.tunel': { etiqueta: 'Desde cualquier red', ayuda: 'También fuera de casa (datos móviles, otra WiFi), con conexión cifrada (https) por Cloudflare. Sin abrir puertos ni crear cuentas.' },
  'remoto.permitir_captura': { etiqueta: 'Ver la pantalla del PC' },
  'remoto.permitir_control': { etiqueta: 'Usar ratón y teclado del PC' },
  'remoto.aviso_en_pc': { etiqueta: 'Avisar en el PC', ayuda: 'Un aviso discreto mientras alguien lo ve o lo controla.' },
  'remoto.puerto': { etiqueta: 'Puerto', avanzado: true },
  'remoto.ntfy': { etiqueta: 'Servidor de la cita', ayuda: 'Dónde deja el PC su dirección (cifrada) para que el móvil lo encuentre desde fuera. Por defecto, ntfy.sh.', avanzado: true },
  'remoto.lanzador': { etiqueta: 'Lanzador para otro ordenador', ayuda: 'Página para entrar desde otro navegador. Vacío = la de PilotoPC en GitHub.', avanzado: true },
  'remoto.permitir_archivos': { etiqueta: 'Ver y pasar archivos', ayuda: 'Que tus dispositivos vean tus carpetas personales, suban y descarguen archivos.' },
  'remoto.permitir_portapapeles': { etiqueta: 'Compartir el portapapeles', ayuda: 'Copiar en el móvil y pegar en el PC, y al revés.' },
  // Avisos
  'avisos.activo': { etiqueta: 'Avisos en el móvil', ayuda: 'Notificaciones aunque la app esté cerrada. Van cifradas: nadie más puede leerlas.' },
  'avisos.tareas': { etiqueta: 'Cuando termina una tarea' },
  'avisos.seguridad': { etiqueta: 'Seguridad', ayuda: 'Un dispositivo nuevo, intentos de entrar o alguien mirando la pantalla.' },
  'avisos.programadas': { etiqueta: 'Si falla algo programado' },
  'avisos.minecraft': { etiqueta: 'Bot de Minecraft', ayuda: 'Victorias, derrotas, si le banean o si necesita que inicies sesión.' },
  'avisos.encendido': { etiqueta: 'Cuando se enciende el PC' },
  // Archivos y portapapeles
  'archivos.carpeta_recibidos': { etiqueta: 'Dónde se guarda lo que subes', ayuda: 'Una carpeta completa del PC. Vacío = Descargas › PilotoPC.', marcador: 'Descargas › PilotoPC' },
  'archivos.todo_el_pc': { etiqueta: 'Dejar ver todo el PC', ayuda: 'Todos los discos, no solo tus carpetas personales. Solo se puede activar desde el propio PC.' },
  'portapapeles.compartir': { etiqueta: 'Mandar al móvil lo que copio', ayuda: 'Lo que copias en el PC le llega al momento al móvil, para pegarlo allí.' },
  // Pantalla remota
  'pantalla.calidad': { etiqueta: 'Calidad', opciones: { auto: 'Automática', alta: 'Alta', media: 'Media', baja: 'Baja' } },
  'pantalla.fps': { etiqueta: 'Fluidez máxima', sufijo: 'fps' },
  'pantalla.codec': {
    etiqueta: 'Formato de vídeo', opciones: { auto: 'Automático', h264: 'H.264', vp8: 'VP8', jpeg: 'Imágenes' }, avanzado: true,
  },
  'pantalla.sonido': { etiqueta: 'Sonido del PC', ayuda: 'Permitir oír en el móvil lo que suena en el PC. Solo se envía cuando activas el altavoz en la pantalla remota.' },
  // Actualizaciones
  'actualizaciones.automaticas': { etiqueta: 'Actualizar solo', ayuda: 'Instala las versiones nuevas sin preguntar (nunca en mitad de una tarea).' },
  'actualizaciones.cada_minutos': { etiqueta: 'Mirar si hay versión nueva cada', sufijo: 'min' },
  'actualizaciones.repo': { etiqueta: 'Repositorio de GitHub', avanzado: true },
  'actualizaciones.rama': { etiqueta: 'Rama', avanzado: true },
  // General
  'general.iniciar_con_windows': { etiqueta: 'Abrir al encender el PC', ayuda: 'Arranca junto al reloj, sin ventana.' },
  'general.cerrar_a_bandeja': { etiqueta: 'La X lo deja junto al reloj', ayuda: 'Así el móvil puede seguir usándolo.' },
  'general.tecla_parar': { etiqueta: 'Tecla para detener', ayuda: 'Para cualquier tarea al instante (p. ej. f12).' },
};

export interface Seccion { id: string; titulo: string; icono: Component; descripcion: string; campos: string[] }

export const SECCIONES: Seccion[] = [
  {
    id: 'ia', titulo: 'Inteligencia artificial', icono: Brain, descripcion: 'El modelo que piensa y su velocidad.',
    campos: ['llm.modelo_texto', 'llm.contexto', 'llm.temperatura', 'llm.tiempo_max', 'llm.pensar', 'llm.motor_integrado',
      'llm.coordenadas', 'llm.backend', 'llm.url', 'llm.api_key'],
  },
  {
    id: 'escritorio', titulo: 'Escritorio', icono: MousePointer2, descripcion: 'Cuando maneja tu pantalla.',
    campos: ['escritorio.monitor', 'escritorio.minimizar_ventana', 'escritorio.retardo', 'escritorio.max_pasos',
      'escritorio.ancho_captura', 'escritorio.modo_juego', 'escritorio.cuadricula', 'escritorio.guardar_capturas'],
  },
  {
    id: 'navegador', titulo: 'Navegador', icono: Globe, descripcion: 'Cuando navega por internet.',
    campos: ['navegador.canal', 'navegador.oculto', 'navegador.cerrar_cookies', 'navegador.perfil_persistente',
      'navegador.mantener_abierto', 'navegador.usar_captura', 'navegador.url_inicial', 'navegador.max_pasos'],
  },
  {
    id: 'minecraft', titulo: 'Minecraft', icono: Bot, descripcion: 'El bot y tu mundo.',
    campos: ['minecraft.submodo', 'minecraft.host', 'minecraft.puerto', 'minecraft.usuario', 'minecraft.dueno',
      'minecraft.prefijo', 'minecraft.escuchar_chat', 'minecraft.reconectar', 'minecraft.auth', 'minecraft.version',
      'minecraft.max_pasos'],
  },
  {
    id: 'pantalla', titulo: 'Pantalla remota', icono: Cast, descripcion: 'Ver y controlar el PC desde el móvil.',
    campos: ['pantalla.calidad', 'pantalla.fps', 'pantalla.sonido', 'pantalla.codec'],
  },
  {
    id: 'movil', titulo: 'Acceso remoto', icono: Smartphone, descripcion: 'Qué pueden hacer tus dispositivos.',
    campos: ['remoto.activo', 'remoto.tunel', 'remoto.permitir_captura', 'remoto.permitir_control', 'remoto.aviso_en_pc', 'remoto.puerto', 'remoto.ntfy', 'remoto.lanzador'],
  },
  {
    id: 'archivos', titulo: 'Archivos y portapapeles', icono: FolderOpen, descripcion: 'Pasar archivos y copiar y pegar.',
    campos: ['remoto.permitir_archivos', 'archivos.carpeta_recibidos', 'archivos.todo_el_pc', 'remoto.permitir_portapapeles', 'portapapeles.compartir'],
  },
  {
    id: 'avisos', titulo: 'Avisos y voz', icono: Bell, descripcion: 'Qué te avisa en el móvil, y la voz.',
    campos: ['avisos.activo', 'avisos.tareas', 'avisos.seguridad', 'avisos.programadas', 'avisos.minecraft', 'avisos.encendido'],
  },
  {
    id: 'general', titulo: 'General', icono: SlidersHorizontal, descripcion: 'Arranque, ventana y teclas.',
    campos: ['general.iniciar_con_windows', 'general.cerrar_a_bandeja', 'general.tecla_parar'],
  },
  {
    id: 'actualizaciones', titulo: 'Actualizaciones', icono: RefreshCw, descripcion: 'Versiones nuevas desde GitHub.',
    campos: ['actualizaciones.automaticas', 'actualizaciones.cada_minutos', 'actualizaciones.repo', 'actualizaciones.rama'],
  },
];

/** Ajustes que desde otro dispositivo se pueden apagar pero no encender. */
export const ENCENDER_SOLO_EN_PC = new Set(['archivos.todo_el_pc']);

export const ORIGEN: Record<string, string> = { pc: 'este PC', movil: 'el móvil', navegador: 'otro navegador' };
