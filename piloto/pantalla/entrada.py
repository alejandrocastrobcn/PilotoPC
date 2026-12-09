"""Ratón y teclado del PC manejados desde el móvil, con la menor espera posible.

Windows: SendInput/SetCursorPos directos (sin las pausas de pyautogui). Otros sistemas: pynput.
Todo pasa por un hilo propio con cola: los movimientos seguidos del ratón se juntan en uno.
Si el móvil se desconecta con una tecla o un botón pulsado, se sueltan solos.
"""
from __future__ import annotations

import queue
import sys
import threading
import time

ES_WINDOWS = sys.platform.startswith("win")

MODIFICADORES = ("ctrl", "shift", "alt", "win")

# Teclas especiales: nombre → (código virtual de Windows, ¿extendida?)
VK = {
    "enter": (0x0D, False), "esc": (0x1B, False), "tab": (0x09, False), "backspace": (0x08, False),
    "space": (0x20, False), "delete": (0x2E, True), "insert": (0x2D, True), "home": (0x24, True),
    "end": (0x23, True), "pageup": (0x21, True), "pagedown": (0x22, True), "left": (0x25, True),
    "up": (0x26, True), "right": (0x27, True), "down": (0x28, True), "shift": (0xA0, False),
    "ctrl": (0xA2, False), "alt": (0xA4, False), "altgr": (0xA5, True), "win": (0x5B, True),
    "menu": (0x5D, True), "printscreen": (0x2C, True), "capslock": (0x14, False), "numlock": (0x90, True),
    "volumeup": (0xAF, True), "volumedown": (0xAE, True), "volumemute": (0xAD, True),
    "playpause": (0xB3, True), "nexttrack": (0xB0, True), "prevtrack": (0xB1, True), "stop": (0xB2, True),
    **{f"f{i}": (0x6F + i, False) for i in range(1, 25)},
}
BOTONES = {"izq": 0, "der": 1, "med": 2}


def _nombre(t: str) -> str:
    t = str(t or "")
    return t if len(t) == 1 else t.lower()


# =============================================================================== Windows ====
if ES_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _u32 = ctypes.WinDLL("user32", use_last_error=True)
    ULONG_PTR = ctypes.c_size_t

    class _MI(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _KI(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _HI(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _U(ctypes.Union):
        _fields_ = [("mi", _MI), ("ki", _KI), ("hi", _HI)]

    class _IN(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    _u32.VkKeyScanW.restype = ctypes.c_short
    _u32.VkKeyScanW.argtypes = [wintypes.WCHAR]
    _BAJA = (0x0002, 0x0008, 0x0020)        # izq, der, med
    _SUBE = (0x0004, 0x0010, 0x0040)

    def _enviar(*e):
        arr = (_IN * len(e))(*e)
        _u32.SendInput(len(e), arr, ctypes.sizeof(_IN))

    def _raton(flags, datos=0, dx=0, dy=0):
        return _IN(type=0, u=_U(mi=_MI(dx, dy, datos & 0xFFFFFFFF, flags, 0, 0)))

    def _teclado(vk=0, scan=0, flags=0):
        return _IN(type=1, u=_U(ki=_KI(vk, scan, flags, 0, 0)))

    class _Motor:
        def mover(self, x, y):
            _u32.SetCursorPos(int(x), int(y))

        def rel(self, dx, dy):
            _enviar(_raton(0x0001, dx=int(dx), dy=int(dy)))

        def boton(self, b, abajo):
            _enviar(_raton((_BAJA if abajo else _SUBE)[b]))

        def rueda(self, dy, dx):
            if dy:
                _enviar(_raton(0x0800, int(dy)))
            if dx:
                _enviar(_raton(0x01000, int(dx)))

        def tecla(self, nombre, abajo):
            """Tecla por nombre ('enter', 'f5'…) o un carácter ('c' → la tecla de la c en este teclado)."""
            subir = 0 if abajo else 0x0002
            if nombre in VK:
                vk, ext = VK[nombre]
                _enviar(_teclado(vk, 0, subir | (0x0001 if ext else 0)))
                return
            r = _u32.VkKeyScanW(nombre)
            if r == -1:
                return
            _enviar(_teclado(r & 0xFF, 0, subir))

        def texto(self, t):
            for ch in t:
                if ch == "\n":
                    self.tecla("enter", True)
                    self.tecla("enter", False)
                    continue
                datos = ch.encode("utf-16-le")
                for i in range(0, len(datos), 2):
                    u = int.from_bytes(datos[i:i + 2], "little")
                    _enviar(_teclado(0, u, 0x0004), _teclado(0, u, 0x0004 | 0x0002))
# ========================================================================== otros (pynput) ====
else:
    class _Motor:
        def __init__(self):
            from pynput import keyboard, mouse
            self._k, self._m = keyboard.Controller(), mouse.Controller()
            self._kb, self._mb = keyboard, mouse
            self._botones = (mouse.Button.left, mouse.Button.right, mouse.Button.middle)
            k = keyboard.Key
            self._esp = {"enter": k.enter, "esc": k.esc, "tab": k.tab, "backspace": k.backspace, "space": k.space,
                         "delete": k.delete, "home": k.home, "end": k.end, "pageup": k.page_up,
                         "pagedown": k.page_down, "left": k.left, "up": k.up, "right": k.right, "down": k.down,
                         "shift": k.shift, "ctrl": k.ctrl, "alt": k.alt, "win": k.cmd, "capslock": k.caps_lock,
                         **{f"f{i}": getattr(k, f"f{i}") for i in range(1, 13)}}
            for n, attr in (("insert", "insert"), ("menu", "menu"), ("printscreen", "print_screen"),
                            ("volumeup", "media_volume_up"), ("volumedown", "media_volume_down"),
                            ("volumemute", "media_volume_mute"), ("playpause", "media_play_pause"),
                            ("nexttrack", "media_next"), ("prevtrack", "media_previous")):
                if hasattr(k, attr):
                    self._esp[n] = getattr(k, attr)

        def mover(self, x, y):
            self._m.position = (int(x), int(y))

        def rel(self, dx, dy):
            self._m.move(int(dx), int(dy))

        def boton(self, b, abajo):
            (self._m.press if abajo else self._m.release)(self._botones[b])

        def rueda(self, dy, dx):
            # pynput solo sabe de «muescas» enteras: se guarda lo que sobra para la próxima vez
            self._resto = getattr(self, "_resto", [0.0, 0.0])
            self._resto[0] += dx / 120
            self._resto[1] += dy / 120
            nx, ny = int(self._resto[0]), int(self._resto[1])
            self._resto[0] -= nx
            self._resto[1] -= ny
            if nx or ny:
                self._m.scroll(nx, ny)

        def tecla(self, nombre, abajo):
            t = self._esp.get(nombre) or (nombre if len(nombre) == 1 else None)
            if t is not None:
                (self._k.press if abajo else self._k.release)(t)

        def texto(self, t):
            self._k.type(t)


class Entrada:
    """Recibe órdenes del móvil (desde el hilo del servidor) y las ejecuta en orden en su propio hilo."""

    def __init__(self, log=None):
        self.log = log or (lambda *a, **k: None)
        self._cola: queue.Queue = queue.Queue(maxsize=500)
        self._motor = None
        self._error: str | None = None
        self._pulsadas: dict[str, set] = {}       # por sesión: teclas y botones que siguen abajo
        self._hilo = threading.Thread(target=self._bucle, name="entrada", daemon=True)
        self._hilo.start()

    @property
    def error(self) -> str | None:
        return self._error

    def poner(self, sesion: str, orden: dict, mon: dict):
        try:
            self._cola.put_nowait((sesion, orden, mon))
        except queue.Full:
            pass

    def soltar(self, sesion: str):
        self._cola.put((sesion, {"t": "_soltar"}, None))

    def _bucle(self):
        while True:
            sesion, o, mon = self._cola.get()
            # juntar movimientos seguidos (solo cuenta el último)
            if o.get("t") == "mover":
                while True:
                    try:
                        s2, o2, m2 = self._cola.get_nowait()
                    except queue.Empty:
                        break
                    if o2.get("t") == "mover" and s2 == sesion:
                        o, mon = o2, m2
                        continue
                    self._hacer(sesion, o, mon)
                    sesion, o, mon = s2, o2, m2
                    break
            self._hacer(sesion, o, mon)

    def _hacer(self, sesion: str, o: dict, mon: dict | None):
        try:
            if self._motor is None:
                self._motor = _Motor()
            self._ejecutar(sesion, o, mon)
            self._error = None
        except Exception as e:  # noqa: BLE001
            if self._error != str(e):
                self._error = str(e)
                self.log(f"⚠ No pude usar el ratón/teclado del PC: {e}", "aviso")

    def _abs(self, o: dict, mon: dict) -> tuple[int, int] | None:
        if "x" not in o or "y" not in o or not mon:
            return None
        x = min(max(float(o["x"]), 0.0), 1.0)
        y = min(max(float(o["y"]), 0.0), 1.0)
        return mon["x"] + round(x * (mon["ancho"] - 1)), mon["y"] + round(y * (mon["alto"] - 1))

    def _ejecutar(self, sesion: str, o: dict, mon: dict | None):
        m = self._motor
        t = o.get("t")
        abajo = self._pulsadas.setdefault(sesion, set())
        if t == "_soltar":
            for clave in sorted(abajo, reverse=True):
                tipo, valor = clave.split(":", 1)
                if tipo == "b":
                    m.boton(int(valor), False)
                else:
                    m.tecla(valor, False)
            self._pulsadas.pop(sesion, None)
            return
        p = self._abs(o, mon) if mon else None
        if t == "mover":
            if p:
                m.mover(*p)
        elif t == "rel":
            m.rel(max(-2000, min(2000, o.get("dx", 0))), max(-2000, min(2000, o.get("dy", 0))))
        elif t == "boton":
            b = BOTONES.get(o.get("b"), 0)
            if p:
                m.mover(*p)
            m.boton(b, bool(o.get("abajo")))
            (abajo.add if o.get("abajo") else abajo.discard)(f"b:{b}")
        elif t == "clic":
            b = BOTONES.get(o.get("b"), 0)
            if p:
                m.mover(*p)
            for _ in range(max(1, min(3, int(o.get("n", 1))))):
                m.boton(b, True)
                m.boton(b, False)
                time.sleep(0.01)
        elif t == "rueda":
            if p:
                m.mover(*p)
            m.rueda(int(max(-2400, min(2400, o.get("dy", 0)))), int(max(-2400, min(2400, o.get("dx", 0)))))
        elif t == "tecla":         # una pulsación completa, con modificadores
            nombre = _nombre(o.get("tecla"))
            mods = [x for x in MODIFICADORES if x in (o.get("mods") or [])]
            for x in mods:
                m.tecla(x, True)
            m.tecla(nombre, True)
            m.tecla(nombre, False)
            for x in reversed(mods):
                m.tecla(x, False)
        elif t in ("tecla_abajo", "tecla_arriba"):
            nombre = _nombre(o.get("tecla"))
            m.tecla(nombre, t == "tecla_abajo")
            (abajo.add if t == "tecla_abajo" else abajo.discard)(f"k:{nombre}")
        elif t == "texto":
            texto = str(o.get("texto", ""))[:2000]
            if texto:
                m.texto(texto)
