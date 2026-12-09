"""Control de ratón y teclado.

* Modo normal: pyautogui (+ escritura Unicode con SendInput en Windows,
  para que funcionen tildes y la ñ).
* Modo juego (Windows): teclas por "scancode" y movimiento de ratón relativo
  con SendInput, que es lo que leen juegos como Minecraft.
"""
from __future__ import annotations

import time

from .util import ES_WINDOWS

# Nombres en español -> nombres de pyautogui
ALIAS_TECLAS = {
    "control": "ctrl", "ctl": "ctrl", "mayus": "shift", "mayús": "shift", "mayusculas": "shift",
    "intro": "enter", "return": "enter", "entrar": "enter", "espacio": "space", "barra": "space",
    "escape": "esc", "suprimir": "delete", "supr": "delete", "del": "delete", "borrar": "backspace",
    "retroceso": "backspace", "tabulador": "tab", "inicio": "home", "fin": "end",
    "arriba": "up", "abajo": "down", "izquierda": "left", "derecha": "right",
    "repag": "pageup", "avpag": "pagedown", "re pag": "pageup", "av pag": "pagedown",
    "windows": "win", "super": "win", "meta": "win", "cmd": "win", "command": "win", "opcion": "alt",
    "altgr": "altright", "imprpant": "printscreen", "insertar": "insert",
    "flecha arriba": "up", "flecha abajo": "down", "flecha izquierda": "left", "flecha derecha": "right",
}

# Scancodes (set 1) para el modo juego
SCANCODES = {
    "esc": 0x01, "1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06, "6": 0x07, "7": 0x08,
    "8": 0x09, "9": 0x0A, "0": 0x0B, "-": 0x0C, "=": 0x0D, "backspace": 0x0E, "tab": 0x0F,
    "q": 0x10, "w": 0x11, "e": 0x12, "r": 0x13, "t": 0x14, "y": 0x15, "u": 0x16, "i": 0x17,
    "o": 0x18, "p": 0x19, "[": 0x1A, "]": 0x1B, "enter": 0x1C, "ctrl": 0x1D, "ctrlleft": 0x1D,
    "a": 0x1E, "s": 0x1F, "d": 0x20, "f": 0x21, "g": 0x22, "h": 0x23, "j": 0x24, "k": 0x25,
    "l": 0x26, ";": 0x27, "'": 0x28, "`": 0x29, "shift": 0x2A, "shiftleft": 0x2A, "\\": 0x2B,
    "z": 0x2C, "x": 0x2D, "c": 0x2E, "v": 0x2F, "b": 0x30, "n": 0x31, "m": 0x32, ",": 0x33,
    ".": 0x34, "/": 0x35, "shiftright": 0x36, "alt": 0x38, "altleft": 0x38, "space": 0x39,
    "capslock": 0x3A, "f1": 0x3B, "f2": 0x3C, "f3": 0x3D, "f4": 0x3E, "f5": 0x3F, "f6": 0x40,
    "f7": 0x41, "f8": 0x42, "f9": 0x43, "f10": 0x44, "f11": 0x57, "f12": 0x58,
    # extendidas (se marcan con 0xE000)
    "up": 0xE048, "down": 0xE050, "left": 0xE04B, "right": 0xE04D, "delete": 0xE053,
    "home": 0xE047, "end": 0xE04F, "pageup": 0xE049, "pagedown": 0xE051, "insert": 0xE052,
    "ctrlright": 0xE01D, "altright": 0xE038,
}

BOTONES = {"izquierdo": "left", "izquierda": "left", "left": "left", "derecho": "right", "derecha": "right",
           "right": "right", "medio": "middle", "central": "middle", "middle": "middle", "rueda": "middle"}


def normalizar_combo(combo: str) -> list[str]:
    combo = (combo or "").strip().lower()
    if not combo:
        return []
    if combo in ALIAS_TECLAS:
        return [ALIAS_TECLAS[combo]]
    if combo == "+":
        return ["+"]
    partes = [p.strip() for p in combo.replace(" + ", "+").split("+") if p.strip()]
    return [ALIAS_TECLAS.get(p, p) for p in partes]


# ------------------------------------------------------------ Windows ----
if ES_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    ULONG_PTR = ctypes.c_size_t

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _UNION(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]

    _INPUT_MOUSE, _INPUT_KEYBOARD = 0, 1
    _KEYEVENTF_EXTENDEDKEY, _KEYEVENTF_KEYUP, _KEYEVENTF_UNICODE, _KEYEVENTF_SCANCODE = 0x1, 0x2, 0x4, 0x8
    _MOUSEEVENTF_MOVE = 0x0001

    def _enviar(*entradas):
        arr = (_INPUT * len(entradas))(*entradas)
        _user32.SendInput(len(entradas), arr, ctypes.sizeof(_INPUT))

    def win_mover_relativo(dx: int, dy: int):
        _enviar(_INPUT(type=_INPUT_MOUSE, u=_UNION(mi=_MOUSEINPUT(int(dx), int(dy), 0, _MOUSEEVENTF_MOVE, 0, 0))))

    def win_scancode(codigo: int, soltar: bool):
        flags = _KEYEVENTF_SCANCODE
        if codigo & 0xE000:
            flags |= _KEYEVENTF_EXTENDEDKEY
        if soltar:
            flags |= _KEYEVENTF_KEYUP
        _enviar(_INPUT(type=_INPUT_KEYBOARD, u=_UNION(ki=_KEYBDINPUT(0, codigo & 0xFF, flags, 0, 0))))

    def win_escribir_unicode(texto: str, intervalo: float = 0.01):
        for ch in texto:
            if ch == "\n":
                win_vk(0x0D)
            else:
                for unidad in _utf16(ch):
                    _enviar(_INPUT(type=_INPUT_KEYBOARD, u=_UNION(ki=_KEYBDINPUT(0, unidad, _KEYEVENTF_UNICODE, 0, 0))),
                            _INPUT(type=_INPUT_KEYBOARD,
                                   u=_UNION(ki=_KEYBDINPUT(0, unidad, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP, 0, 0))))
            if intervalo:
                time.sleep(intervalo)

    def win_vk(vk: int):
        _enviar(_INPUT(type=_INPUT_KEYBOARD, u=_UNION(ki=_KEYBDINPUT(vk, 0, 0, 0, 0))),
                _INPUT(type=_INPUT_KEYBOARD, u=_UNION(ki=_KEYBDINPUT(vk, 0, _KEYEVENTF_KEYUP, 0, 0))))

    def _utf16(ch: str):
        datos = ch.encode("utf-16-le")
        return [int.from_bytes(datos[i:i + 2], "little") for i in range(0, len(datos), 2)]

    def titulo_ventana_activa() -> str:
        hwnd = _user32.GetForegroundWindow()
        largo = _user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(largo + 1)
        _user32.GetWindowTextW(hwnd, buf, largo + 1)
        return buf.value

    def activar_dpi():
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                _user32.SetProcessDPIAware()
            except Exception:
                pass
else:
    def titulo_ventana_activa() -> str:
        return ""

    def activar_dpi():
        pass


class Control:
    """Ejecuta acciones de ratón y teclado. Con simular=True solo las describe."""

    def __init__(self, juego: bool = False, simular: bool = False, log=None):
        self.juego = juego
        self.simular = simular
        self.log = log or (lambda *a, **k: None)
        self._pulsadas: set[str] = set()
        self._botones: set[str] = set()
        self._pg = None
        if not simular:
            import pyautogui  # import tardío: necesita una pantalla
            pyautogui.FAILSAFE = True   # ratón a la esquina superior izquierda = parada de emergencia
            pyautogui.PAUSE = 0.05
            self._pg = pyautogui

    # ---------------------------------------------------------- ratón ----
    def posicion(self):
        if self._pg:
            p = self._pg.position()
            return int(p[0]), int(p[1])
        return None

    def mover(self, x: int, y: int):
        if self.simular:
            return
        self._pg.moveTo(x, y, duration=0.15)

    def click(self, x: int | None, y: int | None, boton: str = "left", veces: int = 1):
        boton = BOTONES.get(str(boton).lower(), "left")
        if self.simular:
            return
        if x is not None and y is not None:
            self._pg.moveTo(x, y, duration=0.15)
        self._pg.click(button=boton, clicks=max(1, min(int(veces or 1), 3)), interval=0.08)

    def arrastrar(self, x, y, x2, y2):
        if self.simular:
            return
        self._pg.moveTo(x, y, duration=0.15)
        self._pg.mouseDown()
        self._pg.moveTo(x2, y2, duration=0.5)
        self._pg.mouseUp()

    def scroll(self, cantidad: int, x=None, y=None):
        if self.simular:
            return
        if x is not None and y is not None:
            self._pg.moveTo(x, y, duration=0.1)
        # pyautogui: positivo = arriba. Una "unidad" del modelo = 1 muesca de rueda
        self._pg.scroll(int(cantidad) * (120 if ES_WINDOWS else 1))

    def mirar(self, dx: int, dy: int, pasos: int = 12):
        """Movimiento relativo (cámara en juegos)."""
        if self.simular:
            return
        dx, dy = int(dx), int(dy)
        hecho_x = hecho_y = 0
        for i in range(1, pasos + 1):
            ox, oy = round(dx * i / pasos) - hecho_x, round(dy * i / pasos) - hecho_y
            hecho_x += ox
            hecho_y += oy
            if ES_WINDOWS:
                win_mover_relativo(ox, oy)
            else:
                self._pg.moveRel(ox, oy, duration=0)
            time.sleep(0.01)

    def mantener_click(self, boton: str, segundos: float, esperar):
        boton = BOTONES.get(str(boton).lower(), "left")
        if self.simular:
            return
        self._pg.mouseDown(button=boton)
        self._botones.add(boton)
        try:
            esperar(segundos)
        finally:
            self._pg.mouseUp(button=boton)
            self._botones.discard(boton)

    # -------------------------------------------------------- teclado ----
    def escribir(self, texto: str):
        if self.simular:
            return
        if ES_WINDOWS:
            win_escribir_unicode(texto)
        elif texto.isascii():
            self._pg.write(texto, interval=0.02)
        else:  # Linux/mac con caracteres especiales: usar portapapeles si existe
            try:
                import pyperclip
                pyperclip.copy(texto)
                self._pg.hotkey("ctrl", "v")
            except Exception:
                self._pg.write(texto, interval=0.02)

    def teclas(self, combo: str):
        partes = normalizar_combo(combo)
        if not partes or self.simular:
            return
        if self.juego and ES_WINDOWS and all(p in SCANCODES for p in partes):
            for p in partes:
                win_scancode(SCANCODES[p], False)
                time.sleep(0.03)
            time.sleep(0.05)
            for p in reversed(partes):
                win_scancode(SCANCODES[p], True)
                time.sleep(0.02)
            return
        if len(partes) == 1:
            self._pg.press(partes[0])
        else:
            self._pg.hotkey(*partes)

    def _abajo(self, tecla):
        if self.juego and ES_WINDOWS and tecla in SCANCODES:
            win_scancode(SCANCODES[tecla], False)
        else:
            self._pg.keyDown(tecla)
        self._pulsadas.add(tecla)

    def _arriba(self, tecla):
        if self.juego and ES_WINDOWS and tecla in SCANCODES:
            win_scancode(SCANCODES[tecla], True)
        else:
            self._pg.keyUp(tecla)
        self._pulsadas.discard(tecla)

    def mantener_tecla(self, combo: str, segundos: float, esperar):
        partes = normalizar_combo(combo)
        if not partes or self.simular:
            return
        for p in partes:
            self._abajo(p)
        try:
            esperar(segundos)
        finally:
            for p in reversed(partes):
                self._arriba(p)

    def soltar_todo(self):
        if self.simular or not self._pg:
            return
        for t in list(self._pulsadas):
            try:
                self._arriba(t)
            except Exception:
                pass
        for b in list(self._botones):
            try:
                self._pg.mouseUp(button=b)
            except Exception:
                pass
        self._botones.clear()
