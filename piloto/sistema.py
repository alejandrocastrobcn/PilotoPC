"""Integración con Windows: abrir al encender el PC y una sola ventana a la vez."""
from __future__ import annotations

import socket
import sys
import threading
from pathlib import Path

from .config import RAIZ

CLAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOMBRE_RUN = "PilotoPC"
PUERTO_INSTANCIA = 47651  # solo 127.0.0.1: avisa a la ventana ya abierta


def _pythonw() -> str:
    for c in (RAIZ / ".venv" / "Scripts" / "pythonw.exe", Path(sys.executable).with_name("pythonw.exe")):
        if c.exists():
            return str(c)
    return sys.executable


def comando_inicio() -> str:
    return f'"{_pythonw()}" "{RAIZ / "pilotopc.py"}" --minimizado'


def inicio_con_windows(activar: bool) -> str | None:
    """Añade o quita PilotoPC del arranque de Windows (solo tu usuario).
    Devuelve un texto de error o None si todo fue bien (o no es Windows)."""
    if not sys.platform.startswith("win"):
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_RUN, 0,
                            winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
            if activar:
                try:
                    actual, _ = winreg.QueryValueEx(k, NOMBRE_RUN)
                except OSError:
                    actual = None
                if actual != comando_inicio():
                    winreg.SetValueEx(k, NOMBRE_RUN, 0, winreg.REG_SZ, comando_inicio())
            else:
                try:
                    winreg.DeleteValue(k, NOMBRE_RUN)
                except FileNotFoundError:
                    pass
        return None
    except OSError as e:
        return str(e)


class InstanciaUnica:
    """Evita abrir PilotoPC dos veces. La segunda vez solo trae al frente la ventana que ya estaba abierta."""

    def __init__(self, al_avisar=None):
        self.al_avisar = al_avisar
        self._sock: socket.socket | None = None

    def adquirir(self) -> bool:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:  # Windows: que nadie más pueda escuchar en el puerto. Resto: REUSEADDR no permite dos a la vez
            if sys.platform.startswith("win"):
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        except OSError:
            pass
        try:
            s.bind(("127.0.0.1", PUERTO_INSTANCIA))
            s.listen(4)
        except OSError:
            s.close()
            return False
        self._sock = s
        threading.Thread(target=self._escuchar, daemon=True).start()
        return True

    def _escuchar(self):
        while self._sock:
            try:
                c, _ = self._sock.accept()
            except OSError:
                return
            try:
                c.settimeout(2)
                datos = c.recv(32)
                if datos.startswith(b"PILOTOPC:MOSTRAR") and self.al_avisar:
                    self.al_avisar()
                while c.recv(32):  # que cierre primero el otro lado (así el puerto queda libre)
                    pass
            except OSError:
                pass
            finally:
                c.close()

    @staticmethod
    def avisar_a_la_abierta() -> bool:
        if sys.platform.startswith("win"):
            try:  # este proceso lo acaba de abrir el usuario: deja que la otra copia se ponga delante
                import ctypes
                ctypes.windll.user32.AllowSetForegroundWindow(-1)   # ASFW_ANY
            except Exception:
                pass
        try:
            with socket.create_connection(("127.0.0.1", PUERTO_INSTANCIA), timeout=2) as c:
                c.sendall(b"PILOTOPC:MOSTRAR")
            return True
        except OSError:
            return False

    def liberar(self):
        s, self._sock = self._sock, None
        if s:
            try:
                s.shutdown(socket.SHUT_RDWR)  # despierta el accept() del otro hilo
            except OSError:
                pass
            try:
                s.close()
            except OSError:
                pass
