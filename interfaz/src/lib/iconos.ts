// Iconos por nombre (los que guarda el PC para botones, carpetas y acciones).
import type { Component } from 'svelte';
import {
  Volume2, Volume1, VolumeX, Play, Pause, SkipForward, SkipBack, Monitor, AppWindow, X, FolderOpen, Activity, Camera,
  MonitorOff, Lock, Moon, RotateCcw, Power, CircleX, LogOut, Zap, Type, Keyboard, Globe, Headphones, Gamepad2, Terminal,
  Mail, MessageCircle, FileText, Folder, Image, Video, Mic, Sun, Coffee, Star, Heart, Rocket, Bot, House, ListTodo,
  Clapperboard, Wifi, Bell, Timer, Calendar, Clipboard, Download, Upload, Settings, Command, Sparkles, Flame, Trophy, Tv,
  Radio, Send, Copy, Scissors, Search, Calculator, Briefcase, BookOpen, Printer, Brush, Palette, Code, Inbox, HardDrive,
  Clock,
} from '@lucide/svelte';

export const ICONOS: Record<string, Component> = {
  'volume-2': Volume2, 'volume-1': Volume1, 'volume-x': VolumeX, play: Play, pause: Pause, 'skip-forward': SkipForward,
  'skip-back': SkipBack, monitor: Monitor, 'app-window': AppWindow, x: X, 'folder-open': FolderOpen, activity: Activity,
  camera: Camera, 'monitor-off': MonitorOff, lock: Lock, moon: Moon, 'rotate-ccw': RotateCcw, power: Power,
  'circle-x': CircleX, 'log-out': LogOut, zap: Zap, type: Type, keyboard: Keyboard, globe: Globe, music: Headphones,
  headphones: Headphones, 'gamepad-2': Gamepad2, terminal: Terminal, mail: Mail, 'message-circle': MessageCircle,
  'file-text': FileText, folder: Folder, image: Image, video: Video, mic: Mic, sun: Sun, coffee: Coffee, star: Star,
  heart: Heart, rocket: Rocket, bot: Bot, house: House, 'list-todo': ListTodo, clapperboard: Clapperboard, wifi: Wifi,
  bell: Bell, timer: Timer, calendar: Calendar, clipboard: Clipboard, download: Download, upload: Upload,
  settings: Settings, command: Command, sparkles: Sparkles, flame: Flame, trophy: Trophy, tv: Tv, radio: Radio,
  send: Send, copy: Copy, scissors: Scissors, search: Search, calculator: Calculator, briefcase: Briefcase,
  'book-open': BookOpen, printer: Printer, brush: Brush, palette: Palette, code: Code, inbox: Inbox,
  'hard-drive': HardDrive, clock: Clock,
};

/** Los que se ofrecen al crear un botón propio (en este orden). */
export const ICONOS_BOTON = [
  'zap', 'play', 'rocket', 'globe', 'gamepad-2', 'headphones', 'clapperboard', 'tv', 'mail', 'message-circle', 'type',
  'keyboard', 'command', 'terminal', 'code', 'folder', 'file-text', 'image', 'camera', 'calculator', 'briefcase',
  'book-open', 'printer', 'palette', 'coffee', 'sun', 'moon', 'star', 'heart', 'flame', 'trophy', 'sparkles', 'bot',
  'house', 'timer', 'bell', 'lock', 'power',
];

export const COLORES: Record<string, { fondo: string; texto: string; nombre: string }> = {
  cian: { fondo: 'rgba(34, 211, 238, 0.14)', texto: '#22d3ee', nombre: 'Cian' },
  violeta: { fondo: 'rgba(139, 92, 246, 0.16)', texto: '#a78bfa', nombre: 'Violeta' },
  verde: { fondo: 'rgba(52, 211, 153, 0.14)', texto: '#34d399', nombre: 'Verde' },
  ambar: { fondo: 'rgba(251, 191, 36, 0.14)', texto: '#fbbf24', nombre: 'Ámbar' },
  rosa: { fondo: 'rgba(244, 114, 182, 0.15)', texto: '#f472b6', nombre: 'Rosa' },
  rojo: { fondo: 'rgba(248, 113, 113, 0.15)', texto: '#f87171', nombre: 'Rojo' },
  gris: { fondo: 'rgba(255, 255, 255, 0.07)', texto: '#c3c8d4', nombre: 'Gris' },
};

export function icono(nombre: string | undefined, porDefecto: Component = Zap): Component {
  return (nombre && ICONOS[nombre]) || porDefecto;
}
