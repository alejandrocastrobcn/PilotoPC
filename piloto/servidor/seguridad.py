"""Seguridad del acceso remoto: actividad reciente y bloqueo de quien prueba llaves a lo loco.

- Cada IP que falla muchas veces (token falso, código de vinculación malo) se bloquea un rato. Los tokens
  son de 256 bits y los códigos caducan en 5 minutos, así que adivinarlos ya es imposible: esto además corta
  el ruido y deja constancia.
- La actividad (vinculaciones, desvinculaciones, PIN fallidos, bloqueos, conexiones desde sitios nuevos) se
  guarda en datos/seguridad.json y se ve en Dispositivos › Actividad.
"""
from __future__ import annotations

import json
import threading
import time
from collections import deque
from pathlib import Path

MAX_EVENTOS = 200
FALLOS_PARA_BLOQUEAR = 20
VENTANA_FALLOS = 600         # s
BLOQUEO = 900                # s
LOCALES = ("127.0.0.1", "::1", "")


class Seguridad:
    def __init__(self, archivo: Path):
        self.archivo = Path(archivo)
        self._lock = threading.Lock()
        self.eventos: deque[dict] = deque(maxlen=MAX_EVENTOS)
        self._fallos: dict[str, list[float]] = {}
        self._bloqueos: dict[str, float] = {}
        self.oyentes = []                      # f(evento)
        try:
            datos = json.loads(self.archivo.read_text(encoding="utf-8"))
            self.eventos.extend(e for e in datos.get("eventos", []) if isinstance(e, dict))
        except (OSError, ValueError):
            pass

    def _guardar(self):
        try:
            self.archivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.archivo.with_suffix(".tmp")
            tmp.write_text(json.dumps({"eventos": list(self.eventos)}, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.archivo)
        except OSError:
            pass

    def anotar(self, tipo: str, texto: str, **extra) -> dict:
        ev = {"ts": round(time.time(), 1), "tipo": tipo, "texto": texto[:200],
              **{k: v for k, v in extra.items() if v not in (None, "")}}
        with self._lock:
            self.eventos.append(ev)
            self._guardar()
        for f in list(self.oyentes):
            try:
                f(ev)
            except Exception:  # noqa: BLE001
                pass
        return ev

    def lista(self, n: int = 60) -> list[dict]:
        with self._lock:
            return list(self.eventos)[-n:][::-1]

    def bloqueada(self, ip: str) -> float:
        """Segundos que le quedan de bloqueo a esta IP (0 = puede pasar)."""
        hasta = self._bloqueos.get(ip, 0)
        if not hasta:
            return 0
        resto = hasta - time.time()
        if resto <= 0:
            self._bloqueos.pop(ip, None)
            return 0
        return resto

    def fallo(self, ip: str, motivo: str, via: str = "") -> bool:
        """Anota un intento fallido. True si con este la IP queda bloqueada."""
        if ip in LOCALES:
            return False
        ahora = time.time()
        with self._lock:
            marcas = [t for t in self._fallos.get(ip, []) if ahora - t < VENTANA_FALLOS]
            marcas.append(ahora)
            self._fallos[ip] = marcas
            if len(self._fallos) > 5000:          # que nadie llene la memoria con IPs distintas
                for vieja in list(self._fallos)[:2500]:
                    self._fallos.pop(vieja, None)
            bloquear = len(marcas) >= FALLOS_PARA_BLOQUEAR and not self.bloqueada(ip)
            if bloquear:
                self._bloqueos[ip] = ahora + BLOQUEO
                self._fallos.pop(ip, None)
        if bloquear:
            self.anotar("bloqueo", f"Bloqueada 15 min por {FALLOS_PARA_BLOQUEAR} intentos fallidos ({motivo})",
                        ip=ip, via=via)
        return bloquear

    def acierto(self, ip: str):
        self._fallos.pop(ip, None)
