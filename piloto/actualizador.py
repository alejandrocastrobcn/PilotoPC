"""Actualizaciones automáticas en segundo plano (antes vivían en la ventana).

Al abrir PilotoPC y luego cada X minutos mira si hay versión nueva en GitHub; si la hay la instala (nunca en
mitad de una tarea) y pide a la app que se reinicie.
"""
from __future__ import annotations

import threading
import time

from . import VERSION
from .util import a_entero


class Actualizador:
    def __init__(self, nucleo, al_reiniciar):
        """`al_reiniciar(cambios)`: la app guarda lo necesario, llama a actualizar.relanzar y se cierra."""
        self.nucleo = nucleo
        self.al_reiniciar = al_reiniciar
        self.buscando = False
        self.pendiente = False      # hay versión nueva pero había una tarea en marcha
        self._avisado_error = False
        self._parar = threading.Event()
        self.estado = {"buscando": False, "ultima": None, "nueva": None, "error": None}
        nucleo.oyentes_estado.append(self._al_cambiar_estado)

    def _emitir(self):
        self.nucleo.emitir({"t": "actualizacion", **self.estado})

    def iniciar(self, primera_en: float = 4.0):
        threading.Thread(target=self._bucle, args=(primera_en,), daemon=True).start()

    def detener(self):
        self._parar.set()

    def _bucle(self, primera_en: float):
        if self._parar.wait(primera_en):
            return
        while not self._parar.is_set():
            self.buscar(automatica=True)
            minutos = max(5, a_entero(self.nucleo.cfg.get("actualizaciones", {}).get("cada_minutos", 30), 30))
            if self._parar.wait(minutos * 60):
                return

    def _al_cambiar_estado(self, ocupado: bool):
        if not ocupado and self.pendiente:
            self.pendiente = False
            threading.Timer(5, lambda: self.buscar(automatica=True)).start()

    def buscar(self, automatica: bool = False, esperar: bool = False) -> str | None:
        """Busca (e instala) una versión nueva. Devuelve un texto si no se puede ahora mismo."""
        ca = dict(self.nucleo.cfg.get("actualizaciones", {}))
        if automatica and not ca.get("automaticas", True):
            return None
        if self.buscando:
            return "Ya estoy buscando actualizaciones."
        if self.nucleo.ocupado:
            if automatica:
                self.pendiente = True
                return None
            return "Espera a que termine la tarea en marcha."
        self.buscando = True
        hilo = threading.Thread(target=self._trabajar, args=(ca, automatica), daemon=True)
        hilo.start()
        if esperar:
            hilo.join()
        return None

    def _trabajar(self, ca: dict, automatica: bool):
        from .actualizar import ErrorActualizacion, descargar_e_instalar, hay_actualizacion
        n = self.nucleo
        reiniciar = False
        self.estado = {**self.estado, "buscando": True, "error": None}
        self._emitir()
        try:
            nueva = hay_actualizacion(ca)
            self.estado = {**self.estado, "ultima": time.time(), "nueva": nueva}
            if not nueva:
                if not automatica:
                    n.log(f"✅ Ya tienes la última versión ({VERSION}).", "resultado")
                return
            n.bloqueo = "PilotoPC se está actualizando; vuelve a intentarlo en unos segundos."
            if n.ocupado:  # justo empezó una tarea: mejor al terminar
                n.bloqueo = None
                self.pendiente = True
                n.log(f"ℹ Hay una versión nueva ({nueva}); se instalará al terminar la tarea.")
                return
            n.log(f"⬆ Nueva versión {nueva} disponible (tienes la {VERSION}). Actualizando…", "titulo")
            cambios = descargar_e_instalar(ca, n.log)
            reiniciar = True
            n.log("🔄 Reiniciando PilotoPC para terminar la actualización…", "titulo")
            self.al_reiniciar(cambios)
        except Exception as e:  # noqa: BLE001
            self.estado = {**self.estado, "error": str(e)}
            if not automatica or not self._avisado_error:  # sin internet: avisar una vez, no cada media hora
                self._avisado_error = True
                texto = f"Actualización: {e}" if isinstance(e, ErrorActualizacion) else f"No se pudo actualizar: {e}"
                n.log(f"⚠ {texto}", "aviso")
        finally:
            if not reiniciar:
                n.bloqueo = None
            self.buscando = False
            self.estado = {**self.estado, "buscando": False}
            self._emitir()
