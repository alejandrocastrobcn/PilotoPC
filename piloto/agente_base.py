"""Bucle común de los agentes: observar -> decidir (IA local) -> actuar."""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field

from .llm import ClienteLLM, Detenido, ErrorLLM  # noqa: F401 — Detenido se usa desde aquí en otros módulos


class TareaCancelada(Exception):
    """Se cancela solo la tarea actual (p. ej. el jugador dijo "bot para" en el chat)."""


@dataclass
class Resultado:
    exito: bool
    resumen: str
    pasos: int = 0
    notas: list = field(default_factory=list)
    segundos: float = 0.0


ACCIONES_FIN = {"terminar", "fallar"}


class AgenteBase:
    nombre = "base"
    usa_vision = False
    max_pasos_defecto = 30

    def __init__(self, cfg: dict, llm: ClienteLLM, log, parar: threading.Event, simular: bool = False):
        self.cfg = cfg
        self.llm = llm
        self.log = log
        self.parar = parar
        self.simular = simular
        self.al_paso = None     # la interfaz: progreso de cada paso (mirando → pensando → actuando)

    def _paso(self, **datos):
        if self.al_paso:
            try:
                self.al_paso(datos)
            except Exception:  # noqa: BLE001 — la interfaz nunca debe parar una tarea
                pass

    # --------------------------------------------------- para subclases ----
    def preparar(self):
        """Se llama una vez antes de la primera repetición."""

    def cerrar(self):
        """Se llama al final de la ejecución."""

    def inicio_tarea(self, instruccion: str):
        """Se llama al empezar cada repetición."""

    def prompt_sistema(self) -> str:
        raise NotImplementedError

    def esquema(self) -> dict:
        raise NotImplementedError

    def observar(self) -> tuple[str, list]:
        """Devuelve (texto_observación, [imágenes PIL])."""
        raise NotImplementedError

    def ejecutar_accion(self, accion: str, d: dict) -> str:
        raise NotImplementedError

    def describir(self, accion: str, d: dict) -> str:
        params = {k: v for k, v in d.items() if k not in ("pensamiento", "accion") and v not in (None, "", [])}
        return f"{accion} {json.dumps(params, ensure_ascii=False)}" if params else accion

    # -------------------------------------------------------- utilidades ----
    def esperar(self, segundos: float):
        if segundos and self.parar.wait(max(0.0, float(segundos))):
            raise Detenido()

    def comprobar_parada(self):
        if self.parar.is_set():
            raise Detenido()

    # ------------------------------------------------------------ bucle ----
    def ejecutar_tarea(self, instruccion: str, max_pasos: int | None = None, contexto: str = "") -> Resultado:
        max_pasos = int(max_pasos or self.max_pasos_defecto)
        historial: list[str] = []
        notas: list[str] = []
        repetidas = 0
        ultima = None
        t0 = time.time()
        errores_llm = 0
        self.inicio_tarea(instruccion)
        for paso in range(1, max_pasos + 1):
            self.comprobar_parada()
            self._paso(paso=paso, max=max_pasos, fase="mirando")
            texto_obs, imagenes = self.observar()
            self.comprobar_parada()
            self._paso(paso=paso, max=max_pasos, fase="pensando")

            partes = [f"TAREA DEL USUARIO:\n{instruccion}"]
            if contexto:
                partes.append(contexto)
            if notas:
                partes.append("NOTAS QUE YA HAS GUARDADO:\n- " + "\n- ".join(notas[-15:]))
            if historial:
                partes.append("ÚLTIMAS ACCIONES (y su resultado):\n" + "\n".join(historial[-10:]))
            if repetidas >= 2:
                partes.append("⚠ Has repetido la misma acción varias veces sin avanzar. "
                              "Prueba una estrategia distinta o usa 'fallar' si es imposible.")
            partes.append(f"OBSERVACIÓN ACTUAL (paso {paso} de {max_pasos}):\n{texto_obs}")
            partes.append("Decide la SIGUIENTE acción. Responde solo con el JSON.")

            try:
                d = self.llm.pedir_json(self.prompt_sistema(), "\n\n".join(partes), imagenes,
                                        esquema=self.esquema(), vision=self.usa_vision)
                errores_llm = 0
            except ErrorLLM as e:
                errores_llm += 1
                self.log(f"❌ {e}", "error")
                if errores_llm >= 2:
                    return Resultado(False, f"Error del modelo: {e}", paso, notas, time.time() - t0)
                self.esperar(2)
                continue

            accion = str(d.get("accion", "")).strip().lower().replace(" ", "_")
            pensamiento = str(d.get("pensamiento", "")).strip()
            if pensamiento:
                self.log(f"💭 {pensamiento}", "pensamiento")
            self.comprobar_parada()

            if accion in ACCIONES_FIN:
                resumen = str(d.get("resultado") or d.get("texto") or pensamiento or "")
                exito = accion == "terminar"
                return Resultado(exito, resumen, paso, notas, time.time() - t0)

            descripcion = self.describir(accion, d)
            self._paso(paso=paso, max=max_pasos, fase="actuando", accion=descripcion[:200], pensamiento=pensamiento[:300])
            if accion == "anotar":
                nota = str(d.get("texto") or d.get("resultado") or "").strip()
                if nota:
                    notas.append(nota)
                    self.log(f"📝 Nota: {nota}", "nota")
                res = "guardado"
            else:
                self.log(f"▶ {descripcion}", "accion")
                try:
                    res = self.ejecutar_accion(accion, d) or "hecho"
                except Detenido:
                    raise
                except Exception as e:  # el modelo verá el error y puede corregir
                    res = f"ERROR: {e}"
                    self.log(f"   ⚠ {e}", "aviso")
                if self.simular:
                    res = f"(simulado) {res}"
                if str(res) not in ("hecho", "esperado") and not str(res).startswith("ERROR"):
                    self.log(f"   → {str(res)[:300]}")
            clave = descripcion
            repetidas = repetidas + 1 if clave == ultima else 0
            ultima = clave
            historial.append(f"{paso}. {descripcion} -> {str(res)[:300]}")
        return Resultado(False, f"Se alcanzó el máximo de {max_pasos} pasos sin terminar.", max_pasos, notas,
                         time.time() - t0)
