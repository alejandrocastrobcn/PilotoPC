"""Avisos: lo importante que pasa en el PC llega al móvil, aunque la app esté cerrada.

Cada aviso:
  · se guarda en el historial (los últimos 100, en datos/avisos.json) → «campana» de la interfaz;
  · se manda al momento a las pantallas abiertas (evento «notificacion»);
  · si hay algún móvil vinculado y el acceso remoto está encendido, se publica CIFRADO en ntfy, en el tema de
    avisos de este PC (= tema de la cita + "_av", misma clave, el tema como dato asociado). La app Android lo
    escucha y enseña una notificación normal. ntfy solo ve un texto ilegible.

ntfy.sh deja unos 250 mensajes al día por IP: los avisos seguidos se agrupan y hay un tope diario.
"""
from __future__ import annotations

import json
import secrets
import threading
import time
from collections import deque
from pathlib import Path

from ..config import CARPETA_DATOS

MAX_HISTORIAL = 100
TOPE_DIARIO = 150             # mensajes a ntfy al día (ntfy.sh admite ~250 por IP)
SEPARACION = 4.0              # s mínimos entre dos publicaciones
TIPOS = ("tarea", "seguridad", "programada", "archivo", "pc", "minecraft")
NIVELES = ("info", "ok", "aviso", "error")


def tema_avisos(tema_cita: str) -> str:
    return tema_cita + "_av"


class Avisos:
    def __init__(self, servidor, archivo: Path | None = None):
        self.s = servidor
        self.archivo = Path(archivo or CARPETA_DATOS / "avisos.json")
        self._lock = threading.Lock()
        self.lista: deque[dict] = deque(maxlen=MAX_HISTORIAL)
        self._cola: deque[dict] = deque(maxlen=50)
        self._hay = threading.Event()
        self._parar = threading.Event()
        self._hilo: threading.Thread | None = None
        self._dia = ""
        self._enviados_hoy = 0
        self._tope_avisado = False
        self.ultimo_error: str | None = None
        self.publicados = 0
        try:
            datos = json.loads(self.archivo.read_text(encoding="utf-8"))
            self.lista.extend(a for a in datos.get("avisos", []) if isinstance(a, dict))
        except (OSError, ValueError):
            pass
        servidor.extras["avisos"] = self

    # --------------------------------------------------------------------- ajustes ----
    @property
    def cfg(self) -> dict:
        return self.s.nucleo.cfg.get("avisos", {})

    def quiere(self, tipo: str) -> bool:
        """¿Se manda al móvil este tipo de aviso?"""
        c = self.cfg
        if not c.get("activo", True):
            return False
        return bool(c.get({"tarea": "tareas", "programada": "programadas", "pc": "encendido"}.get(tipo, tipo), True))

    # ---------------------------------------------------------------------- crear ----
    def nuevo(self, tipo: str, titulo: str, texto: str = "", nivel: str = "info", push: bool = True,
              silencioso: bool = False, **datos) -> dict:
        """Crea un aviso. `silencioso`: la interfaz ya lo enseña de otra forma (no repetir la notificación)."""
        a = {"id": secrets.token_hex(5), "ts": round(time.time(), 1), "tipo": tipo if tipo in TIPOS else "pc",
             "titulo": str(titulo)[:120], "texto": str(texto or "")[:400],
             "nivel": nivel if nivel in NIVELES else "info", **{k: v for k, v in datos.items() if v is not None}}
        with self._lock:
            self.lista.append(a)
            self._guardar()
        self.s.emitir({"t": "notificacion", "aviso": a, "silencioso": silencioso})
        if push and self.quiere(a["tipo"]):
            self._cola.append(a)
            self._hay.set()
        return a

    def historial(self, n: int = MAX_HISTORIAL) -> list[dict]:
        with self._lock:
            return list(self.lista)[-n:][::-1]

    def vaciar(self):
        with self._lock:
            self.lista.clear()
            self._guardar()
        self.s.emitir({"t": "notificaciones"})

    def _guardar(self):
        try:
            self.archivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.archivo.with_suffix(".tmp")
            tmp.write_text(json.dumps({"avisos": list(self.lista)}, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.archivo)
        except OSError:
            pass

    # ------------------------------------------------------------- envío al móvil ----
    def iniciar(self):
        if self._hilo and self._hilo.is_alive():
            return
        self._parar.clear()
        self._hilo = threading.Thread(target=self._bucle, name="avisos", daemon=True)
        self._hilo.start()

    def detener(self):
        self._parar.set()
        self._hay.set()

    def _hay_movil(self) -> bool:
        return any(d.get("tipo") == "movil" for d in self.s.dispositivos.lista())

    def _bucle(self):
        while not self._parar.is_set():
            self._hay.wait(60)
            self._hay.clear()
            if self._parar.is_set():
                return
            self._parar.wait(0.8)                  # juntar los que llegan seguidos
            lote = []
            while self._cola:
                lote.append(self._cola.popleft())
            if not lote:
                continue
            if not self.s.remoto_activo or not self._hay_movil():
                continue
            if not self._cupo():
                continue
            principal = lote[-1] if len(lote) == 1 else {
                **lote[-1], "agrupados": len(lote),
                "texto": (lote[-1]["texto"] + f"\n(y {len(lote) - 1} aviso{'s' if len(lote) > 2 else ''} más)").strip()}
            self.publicar(principal)
            self._parar.wait(SEPARACION)

    def _cupo(self) -> bool:
        dia = time.strftime("%Y-%m-%d")
        if dia != self._dia:
            self._dia, self._enviados_hoy, self._tope_avisado = dia, 0, False
        if self._enviados_hoy >= TOPE_DIARIO:
            if not self._tope_avisado:
                self._tope_avisado = True
                self.s.nucleo.log("ℹ Hoy ya se han mandado muchos avisos al móvil: los siguientes solo se verán "
                                  "en la campana de PilotoPC hasta mañana.", "aviso")
            return False
        self._enviados_hoy += 1
        return True

    def publicar(self, a: dict) -> bool:
        """Publica un aviso cifrado en el tema de avisos (para la app Android). Bloquea: llámalo en un hilo."""
        from ..cita import cifrar, publicar
        cita = self.s.cita
        tema = tema_avisos(cita.tema)
        carga = {"v": 2, "pc": self.s.pc["id"], **{k: a[k] for k in ("id", "ts", "tipo", "titulo", "texto", "nivel")},
                 **({"envio": a["envio"]} if a.get("envio") else {})}
        try:
            publicar(cita.servidor, tema, cifrar(cita.clave, tema, carga), espera=15)
        except Exception as e:  # noqa: BLE001
            self.ultimo_error = str(e)[:200]
            return False
        self.ultimo_error = None
        self.publicados += 1
        return True

    def datos_qr(self) -> dict:
        """Lo que necesita el móvil para escuchar los avisos (va con la cita al vincular)."""
        return {"tema": tema_avisos(self.s.cita.tema)}
