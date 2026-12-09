"""Descubrimiento en la WiFi: la app del móvil pregunta por UDP «¿hay algún PilotoPC?» y respondemos.

Solo se cuenta lo mínimo (nombre del PC, versión, puerto e identificador): nada que permita entrar.
"""
from __future__ import annotations

import json
import socket
import threading

PUERTO_DESCUBRIR = 8766


def ip_local() -> str:
    """IP del PC en la red local (no envía nada a Internet)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def ips_locales() -> list[str]:
    """Todas las IPv4 privadas del PC (WiFi, cable…), la principal primero."""
    ips = [ip_local()]
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    privadas = [ip for ip in ips if ip.startswith(("10.", "192.168.")) or
                (ip.startswith("172.") and 16 <= int(ip.split(".")[1]) <= 31)]
    return privadas or [ip for ip in ips if not ip.startswith("127.")] or ["127.0.0.1"]


class Descubridor:
    def __init__(self, presentacion):
        """`presentacion()` devuelve el diccionario que se responde."""
        self.presentacion = presentacion
        self._sock: socket.socket | None = None

    def iniciar(self) -> bool:
        if self._sock:
            return True
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", PUERTO_DESCUBRIR))
        except OSError:
            return False  # sin descubrimiento automático: el móvil puede usar el QR o el túnel
        self._sock = s
        threading.Thread(target=self._escuchar, args=(s,), daemon=True).start()
        return True

    def _escuchar(self, s: socket.socket):
        while self._sock is s:
            try:
                datos, origen = s.recvfrom(256)
            except OSError:
                return
            if datos.strip().startswith(b"PILOTOPC?"):
                try:
                    s.sendto(json.dumps(self.presentacion()).encode("utf-8"), origen)
                except OSError:
                    pass

    def detener(self):
        s, self._sock = self._sock, None
        if s:
            try:
                s.close()
            except OSError:
                pass
