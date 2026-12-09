"""Captura de la pantalla del PC para verla desde el móvil.

Una sola captura por monitor, compartida por todos los que miran (cada uno con su codificador):
  · Windows: dxcam (Desktop Duplication: rápida y solo entrega fotogramas cuando algo cambia).
  · Reserva (y otros sistemas): mss, con detección barata de cambios.
El cursor no viene en la imagen: se manda aparte (posición y forma) y lo dibuja el móvil.
"""
from __future__ import annotations

import sys
import threading
import time

import numpy as np

ES_WINDOWS = sys.platform.startswith("win")


def monitores() -> list[dict]:
    """Monitores del PC (n empieza en 1, como en Ajustes › Escritorio)."""
    from ..util import abrir_mss
    with abrir_mss() as m:
        lista = [{"n": i, "x": x["left"], "y": x["top"], "ancho": x["width"], "alto": x["height"]}
                 for i, x in enumerate(m.monitors) if i > 0]
    for d in lista:
        d["principal"] = d["x"] == 0 and d["y"] == 0
    if lista and not any(d["principal"] for d in lista):
        lista[0]["principal"] = True
    return lista


# --------------------------------------------------------------------------- cursor ----
if ES_WINDOWS:
    import ctypes
    from ctypes import wintypes

    class _CURSORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hCursor", wintypes.HANDLE),
                    ("ptScreenPos", wintypes.POINT)]

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.LoadCursorW.restype = wintypes.HANDLE
    _user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    _FORMAS = {}
    for _nombre, _id in (("flecha", 32512), ("texto", 32513), ("espera", 32514), ("cruz", 32515),
                         ("redim_nwse", 32642), ("redim_nesw", 32643), ("redim_we", 32644),
                         ("redim_ns", 32645), ("mover", 32646), ("prohibido", 32648), ("mano", 32649),
                         ("progreso", 32650)):
        try:
            _FORMAS[_user32.LoadCursorW(None, ctypes.c_void_p(_id))] = _nombre
        except OSError:
            pass

    def cursor() -> tuple[int, int, bool, str]:
        """(x, y, visible, forma) en píxeles del escritorio virtual."""
        ci = _CURSORINFO(cbSize=ctypes.sizeof(_CURSORINFO))
        if not _user32.GetCursorInfo(ctypes.byref(ci)):
            return 0, 0, False, "flecha"
        return ci.ptScreenPos.x, ci.ptScreenPos.y, bool(ci.flags & 1), _FORMAS.get(ci.hCursor, "flecha")
else:
    _raton = None

    def cursor() -> tuple[int, int, bool, str]:
        global _raton
        try:
            if _raton is None:
                from pynput.mouse import Controller
                _raton = Controller()
            x, y = _raton.position
            return int(x), int(y), True, "flecha"
        except Exception:  # noqa: BLE001
            return 0, 0, False, "flecha"


# ------------------------------------------------------------------------- capturadores ----
class _CapturaMss:
    nombre = "mss"

    def __init__(self, mon: dict):
        from ..util import abrir_mss
        self.m = abrir_mss()
        self.region = {"left": mon["x"], "top": mon["y"], "width": mon["ancho"], "height": mon["alto"]}
        self._muestra = None

    def tomar(self) -> np.ndarray | None:
        """BGRA (alto, ancho, 4), o None si no ha cambiado nada desde la última vez."""
        img = self.m.grab(self.region)
        arr = np.frombuffer(img.raw, dtype=np.uint8).reshape(img.height, img.width, 4)
        muestra = arr[::7, ::7].copy()          # comparar 1 de cada 49 píxeles basta para notar cambios
        if self._muestra is not None and np.array_equal(muestra, self._muestra):
            return None
        self._muestra = muestra
        return arr

    def cerrar(self):
        try:
            self.m.close()
        except Exception:  # noqa: BLE001
            pass


class _CapturaDxcam:
    nombre = "dxcam"

    def __init__(self, mon: dict, indice: int):
        import dxcam
        # El orden de las salidas de DXGI no siempre es el de mss: pruebo primero la que toca
        # y, si su posición o tamaño no cuadran, las demás.
        for i in [indice] + [j for j in range(8) if j != indice]:
            try:
                cam = dxcam.create(output_idx=i, output_color="BGRA", max_buffer_len=2)
            except Exception:  # noqa: BLE001  (no hay más salidas)
                if i == indice:
                    raise
                break
            if cam is None:
                continue
            if self._cuadra(cam, mon):
                self.cam = cam
                return
            try:
                cam.release()
            except Exception:  # noqa: BLE001
                pass
            del cam
        raise RuntimeError(f"dxcam no encontró la pantalla {mon['ancho']}×{mon['alto']} en ({mon['x']}, {mon['y']})")

    @staticmethod
    def _cuadra(cam, mon: dict) -> bool:
        if (cam.width, cam.height) != (mon["ancho"], mon["alto"]):
            return False
        try:
            r = cam._output.desc.DesktopCoordinates
            return (r.left, r.top) == (mon["x"], mon["y"])
        except Exception:  # noqa: BLE001  (versión de dxcam sin ese dato: me fío del tamaño)
            return True

    def tomar(self) -> np.ndarray | None:
        return self.cam.grab()      # None = nada nuevo

    def cerrar(self):
        try:
            self.cam.release()
            del self.cam
        except Exception:  # noqa: BLE001
            pass


def _abrir_capturador(mon: dict, log):
    if ES_WINDOWS:
        try:
            return _CapturaDxcam(mon, mon["n"] - 1)
        except Exception as e:  # noqa: BLE001
            log(f"ℹ Captura rápida no disponible ({str(e)[:120]}); uso la normal.")
    return _CapturaMss(mon)


class FuenteMonitor:
    """Hilo que captura un monitor mientras alguien lo mira. Guarda el último fotograma y su versión."""

    def __init__(self, mon: dict, log):
        self.mon = mon
        self.log = log
        self.fps = 30
        self.ultimo: np.ndarray | None = None
        self.version = 0
        self.error: str | None = None
        self.motor = ""
        self.cambio = threading.Condition()
        self._vivo = True
        self._suscritos = 0
        self.hilo = threading.Thread(target=self._bucle, name=f"captura-{mon['n']}", daemon=True)
        self.hilo.start()

    def _bucle(self):
        cap = None
        fallos = 0
        try:
            while self._vivo:
                t0 = time.perf_counter()
                try:
                    if cap is None:
                        cap = _abrir_capturador(self.mon, self.log)
                        self.motor = cap.nombre
                    arr = cap.tomar()
                    fallos = 0
                    self.error = None
                except Exception as e:  # noqa: BLE001  (p. ej. cambia la resolución o sale la pantalla de UAC)
                    fallos += 1
                    self.error = str(e)[:200]
                    if cap is not None:
                        cap.cerrar()
                        cap = None
                    time.sleep(min(2.0, 0.2 * fallos))
                    continue
                if arr is not None:
                    with self.cambio:
                        self.ultimo = arr
                        self.version += 1
                        self.cambio.notify_all()
                espera = 1 / max(1, self.fps) - (time.perf_counter() - t0)
                if espera > 0:
                    time.sleep(espera)
        finally:
            if cap is not None:
                cap.cerrar()

    def esperar(self, vista: int, tiempo: float) -> tuple[int, np.ndarray | None]:
        """Espera un fotograma más nuevo que `vista` (o hasta `tiempo` s). Devuelve (versión, imagen)."""
        with self.cambio:
            if self.version <= vista:
                self.cambio.wait(tiempo)
            return self.version, self.ultimo

    def detener(self):
        self._vivo = False
        with self.cambio:
            self.cambio.notify_all()
        if self.hilo is not threading.current_thread():
            self.hilo.join(1.5)       # dxcam no deja abrir otra vez la misma pantalla hasta soltarla


class Capturas:
    """Reparte una FuenteMonitor por monitor entre las sesiones que miran."""

    def __init__(self, log):
        self.log = log
        self._fuentes: dict[int, tuple[FuenteMonitor, int]] = {}
        self._cerrojo = threading.Lock()

    def tomar(self, mon: dict, fps: int) -> FuenteMonitor:
        with self._cerrojo:
            f, n = self._fuentes.get(mon["n"], (None, 0))
            if f is None or (f.mon["ancho"], f.mon["alto"], f.mon["x"], f.mon["y"]) != \
                    (mon["ancho"], mon["alto"], mon["x"], mon["y"]):
                if f is not None:
                    f.detener()
                f, n = FuenteMonitor(mon, self.log), 0
            f.fps = max(f.fps if n else 1, fps)
            self._fuentes[mon["n"]] = (f, n + 1)
            return f

    def soltar(self, fuente: FuenteMonitor):
        with self._cerrojo:
            f, n = self._fuentes.get(fuente.mon["n"], (None, 0))
            if f is not fuente:
                fuente.detener()
                return
            if n <= 1:
                f.detener()
                del self._fuentes[fuente.mon["n"]]
            else:
                self._fuentes[fuente.mon["n"]] = (f, n - 1)

    def detener(self):
        with self._cerrojo:
            for f, _ in self._fuentes.values():
                f.detener()
            self._fuentes.clear()
