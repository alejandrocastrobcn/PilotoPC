"""Programar tareas: que PilotoPC haga algo solo, a una hora o cada cierto tiempo.

Qué se puede programar: una tarea guardada de la IA, una macro o una acción rápida (apagar, bloquear…).
Cuándo:
  {"tipo": "una_vez", "fecha": "2026-12-24", "hora": "08:30"}
  {"tipo": "diario", "hora": "08:30"}
  {"tipo": "semanal", "hora": "08:30", "dias": [0, 1, 2, 3, 4]}     (0 = lunes … 6 = domingo)
  {"tipo": "cada", "minutos": 30, "desde": "08:00", "hasta": "22:00"}   (desde/hasta opcionales)
  {"tipo": "al_iniciar"}                                            (al abrir PilotoPC, tras un minuto)

Siempre en la hora local del PC. Si a la hora indicada el PC estaba apagado o dormido, esa vez se salta (o se
hace al volver, si «recuperar» está marcado). Si la IA está ocupada, se reintenta cada minuto durante 30 min.
"""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from ..config import CARPETA_DATOS

MAX_PROGRAMAS = 100
TARDE = 15 * 60                 # s: si se llega más tarde que esto, el PC estaba apagado/dormido
REINTENTAR_DURANTE = 30 * 60    # s
HORA = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


class ProgramaError(Exception):
    pass


def _hora(v, campo="hora") -> str:
    v = str(v or "").strip()
    if len(v) == 4 and v[1] == ":":
        v = "0" + v
    if not HORA.match(v):
        raise ProgramaError(f"La {campo} debe ser HH:MM.")
    return v


def limpiar_cuando(c) -> dict:
    if not isinstance(c, dict):
        raise ProgramaError("Falta cuándo.")
    t = c.get("tipo")
    if t == "una_vez":
        try:
            f = date.fromisoformat(str(c.get("fecha")))
        except ValueError:
            raise ProgramaError("Elige la fecha.") from None
        return {"tipo": t, "fecha": f.isoformat(), "hora": _hora(c.get("hora"))}
    if t == "diario":
        return {"tipo": t, "hora": _hora(c.get("hora"))}
    if t == "semanal":
        dias = sorted({int(d) for d in (c.get("dias") or []) if str(d).isdigit() and 0 <= int(d) <= 6})
        if not dias:
            raise ProgramaError("Elige al menos un día de la semana.")
        return {"tipo": t, "hora": _hora(c.get("hora")), "dias": dias}
    if t == "cada":
        try:
            minutos = int(c.get("minutos"))
        except (TypeError, ValueError):
            raise ProgramaError("¿Cada cuántos minutos?") from None
        if not 5 <= minutos <= 7 * 24 * 60:
            raise ProgramaError("Entre 5 minutos y una semana.")
        r = {"tipo": t, "minutos": minutos}
        if c.get("desde") or c.get("hasta"):
            r["desde"], r["hasta"] = _hora(c.get("desde") or "00:00", "hora de inicio"), _hora(c.get("hasta") or "23:59", "hora de fin")
        return r
    if t == "al_iniciar":
        return {"tipo": t}
    raise ProgramaError("Tipo de programación desconocido.")


def _en(fecha: date, hora: str) -> datetime:
    h, m = map(int, hora.split(":"))
    return datetime(fecha.year, fecha.month, fecha.day, h, m)


def siguiente(c: dict, despues: datetime) -> datetime | None:
    """La próxima vez (hora local) estrictamente después de `despues`. None si ya no toca nunca."""
    t = c["tipo"]
    if t == "una_vez":
        cuando = _en(date.fromisoformat(c["fecha"]), c["hora"])
        return cuando if cuando > despues else None
    if t in ("diario", "semanal"):
        for i in range(0, 8):
            d = despues.date() + timedelta(days=i)
            if t == "semanal" and d.weekday() not in c["dias"]:
                continue
            cuando = _en(d, c["hora"])
            if cuando > despues:
                return cuando
        return None
    if t == "cada":
        paso = timedelta(minutes=c["minutos"])
        cuando = (despues + paso).replace(second=0, microsecond=0)
        if "desde" in c:
            desde, hasta = c["desde"], c["hasta"]
            for _ in range(3):
                hhmm = cuando.strftime("%H:%M")
                dentro = (desde <= hhmm <= hasta) if desde <= hasta else (hhmm >= desde or hhmm <= hasta)
                if dentro:
                    break
                inicio = _en(cuando.date(), desde)
                cuando = inicio if inicio > despues else _en(cuando.date() + timedelta(days=1), desde)
        return cuando
    return None


def describir(c: dict) -> str:
    t = c["tipo"]
    if t == "una_vez":
        return f"El {date.fromisoformat(c['fecha']).strftime('%d/%m/%Y')} a las {c['hora']}"
    if t == "diario":
        return f"Todos los días a las {c['hora']}"
    if t == "semanal":
        if c["dias"] == [0, 1, 2, 3, 4]:
            dias = "De lunes a viernes"
        elif c["dias"] == [5, 6]:
            dias = "Los fines de semana"
        else:
            nombres = [DIAS[d] for d in c["dias"]]
            dias = "Los " + (", ".join(nombres[:-1]) + " y " + nombres[-1] if len(nombres) > 1 else nombres[0])
        return f"{dias} a las {c['hora']}"
    if t == "cada":
        m = c["minutos"]
        cada = f"Cada {m} min" if m < 60 or m % 60 else ("Cada hora" if m == 60 else f"Cada {m // 60} h")
        return cada + (f", de {c['desde']} a {c['hasta']}" if "desde" in c else "")
    return "Al abrir PilotoPC"


class Programador:
    def __init__(self, servidor, archivo: Path | None = None):
        self.s = servidor
        self.archivo = Path(archivo or CARPETA_DATOS / "programas.json")
        self._lock = threading.Lock()
        self.lista: list[dict] = self._cargar()
        self._parar = threading.Event()
        self._despertar = threading.Event()
        self._hilo: threading.Thread | None = None
        servidor.extras["programador"] = self
        servidor.nucleo.oyentes_evento.append(self._al_evento)

    # ---------------------------------------------------------------- guardar ----
    def _cargar(self) -> list[dict]:
        try:
            datos = json.loads(self.archivo.read_text(encoding="utf-8"))
            return [p for p in datos.get("programas", []) if isinstance(p, dict) and p.get("id")]
        except (OSError, ValueError):
            return []

    def _guardar(self):
        try:
            self.archivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.archivo.with_suffix(".tmp")
            tmp.write_text(json.dumps({"programas": [{k: v for k, v in p.items() if not k.startswith("_")}
                                                     for p in self.lista]}, ensure_ascii=False, indent=1),
                           encoding="utf-8")
            tmp.replace(self.archivo)
        except OSError:
            pass

    def publico(self, p: dict) -> dict:
        return {**{k: v for k, v in p.items() if not k.startswith("_")}, "descripcion": describir(p["cuando"]),
                "que_texto": self._que_texto(p["que"]), "esperando": bool(p.get("_reintentar_hasta"))}

    def todos(self) -> list[dict]:
        with self._lock:
            return [self.publico(p) for p in sorted(self.lista, key=lambda p: (not p.get("activo"), p.get("proxima") or 9e12))]

    def _que_texto(self, que: dict) -> str:
        t = que.get("tipo")
        if t == "tarea":
            return f"Tarea «{que.get('nombre')}»"
        if t == "macro":
            m = self.s.extras["macros"].buscar(que.get("id", "")) if "macros" in self.s.extras else None
            return f"Macro «{m['nombre']}»" if m else "Macro (borrada)"
        if t == "accion":
            from .acciones import CATALOGO
            a = que.get("accion", {})
            if a.get("tipo") == "sistema":
                return CATALOGO.get(a.get("id"), ("Acción",))[0]
            return {"atajo": "Atajo de teclado", "texto": "Escribir un texto", "abrir": f"Abrir {a.get('destino', '')}"}.get(
                a.get("tipo"), "Acción")
        return "?"

    def _limpiar_que(self, q) -> dict:
        if not isinstance(q, dict):
            raise ProgramaError("¿Qué hay que hacer?")
        t = q.get("tipo")
        if t == "tarea":
            nombre = str(q.get("nombre") or "")
            if not any(x["nombre"] == nombre for x in self.s.nucleo.tareas):
                raise ProgramaError("Elige una tarea guardada.")
            return {"tipo": "tarea", "nombre": nombre}
        if t == "macro":
            if "macros" not in self.s.extras or not self.s.extras["macros"].buscar(str(q.get("id") or "")):
                raise ProgramaError("Elige una macro.")
            return {"tipo": "macro", "id": q["id"]}
        if t == "accion":
            from .acciones import AccionError, limpiar_accion
            try:
                a = limpiar_accion(q.get("accion"))
            except AccionError as e:
                raise ProgramaError(str(e)) from None
            if a["tipo"] in ("tarea", "macro"):
                return self._limpiar_que({"tipo": a["tipo"], **{k: v for k, v in a.items() if k != "tipo"}})
            return {"tipo": "accion", "accion": a}
        raise ProgramaError("¿Qué hay que hacer?")

    def poner(self, datos: dict) -> dict:
        """Crea o actualiza (si trae un id que existe) un programa."""
        if not isinstance(datos, dict):
            raise ProgramaError("Datos no válidos.")
        cuando = limpiar_cuando(datos.get("cuando"))
        que = self._limpiar_que(datos.get("que"))
        nombre = str(datos.get("nombre") or "").strip()[:80]
        activo = bool(datos.get("activo", True))
        ahora = datetime.now()
        with self._lock:
            p = next((x for x in self.lista if x["id"] == datos.get("id")), None)
            if p is None:
                if len(self.lista) >= MAX_PROGRAMAS:
                    raise ProgramaError(f"Como mucho {MAX_PROGRAMAS} programaciones.")
                p = {"id": secrets.token_hex(5), "creado": round(time.time()), "ultima": None}
                self.lista.append(p)
            p.update(nombre=nombre, que=que, cuando=cuando, activo=activo, avisar=bool(datos.get("avisar", True)),
                     recuperar=bool(datos.get("recuperar", False)))
            p.pop("_reintentar_hasta", None)
            if cuando["tipo"] == "una_vez" and not (siguiente(cuando, ahora)):
                raise ProgramaError("Esa fecha y hora ya han pasado.")
            p["proxima"] = self._proxima(p, ahora)
            self._guardar()
            res = self.publico(p)
        self._despertar.set()
        self.s.emitir({"t": "programas"})
        return res

    def _proxima(self, p: dict, ahora: datetime) -> float | None:
        if not p.get("activo"):
            return None
        if p["cuando"]["tipo"] == "al_iniciar":
            return None                                  # se pone al arrancar
        s = siguiente(p["cuando"], ahora)
        return s.timestamp() if s else None

    def activar(self, id_: str, activo: bool) -> dict:
        with self._lock:
            p = next((x for x in self.lista if x["id"] == id_), None)
            if not p:
                raise ProgramaError("Ya no existe.")
            if activo and p["cuando"]["tipo"] == "una_vez" and not siguiente(p["cuando"], datetime.now()):
                raise ProgramaError("Esa fecha y hora ya han pasado: edítala para volver a activarla.")
            p["activo"] = activo
            p.pop("_reintentar_hasta", None)
            p["proxima"] = self._proxima(p, datetime.now())
            self._guardar()
            res = self.publico(p)
        self._despertar.set()
        self.s.emitir({"t": "programas"})
        return res

    def borrar(self, id_: str) -> bool:
        with self._lock:
            antes = len(self.lista)
            self.lista = [p for p in self.lista if p["id"] != id_]
            if len(self.lista) == antes:
                return False
            self._guardar()
        self.s.emitir({"t": "programas"})
        return True

    # ---------------------------------------------------------------- bucle ----
    def iniciar(self):
        if self._hilo and self._hilo.is_alive():
            return
        ahora = time.time()
        with self._lock:
            for p in self.lista:
                if p.get("activo") and p["cuando"]["tipo"] == "al_iniciar":
                    p["proxima"] = ahora + 60
        self._parar.clear()
        self._hilo = threading.Thread(target=self._bucle, name="programador", daemon=True)
        self._hilo.start()

    def detener(self):
        self._parar.set()
        self._despertar.set()

    def _bucle(self):
        while not self._parar.is_set():
            try:
                self._revisar()
            except Exception as e:  # noqa: BLE001
                self.s.nucleo.log(f"⚠ Programador: {e}", "aviso")
            self._despertar.wait(self._cuanto_esperar())
            self._despertar.clear()

    def _cuanto_esperar(self) -> float:
        with self._lock:
            proximas = [p["proxima"] for p in self.lista if p.get("activo") and p.get("proxima")]
            reintentos = any(p.get("_reintentar_hasta") for p in self.lista)
        espera = 30.0
        if proximas:
            espera = min(espera, max(0.5, min(proximas) - time.time()))
        if reintentos:
            espera = min(espera, 60.0)
        return espera

    def _revisar(self):
        ahora = time.time()
        a_lanzar = []
        cambios = False
        with self._lock:
            for p in self.lista:
                if not p.get("activo"):
                    continue
                reintento = p.get("_reintentar_hasta")
                if reintento:
                    if ahora > reintento:
                        p.pop("_reintentar_hasta", None)
                        self._apuntar(p, False, "No se hizo: la IA estuvo ocupada todo el rato.")
                        cambios = True
                    elif ahora - p.get("_ultimo_intento", 0) >= 55:
                        a_lanzar.append(p)
                    continue
                proxima = p.get("proxima")
                if not proxima or proxima > ahora:
                    continue
                tarde = ahora - proxima > TARDE and p["cuando"]["tipo"] != "al_iniciar"
                p["proxima"] = None if p["cuando"]["tipo"] in ("una_vez", "al_iniciar") else \
                    self._proxima(p, datetime.now())
                if p["cuando"]["tipo"] == "una_vez":
                    p["activo"] = False
                cambios = True
                if tarde and not p.get("recuperar"):
                    self._apuntar(p, None, f"Se saltó: el PC estaba apagado o dormido a las "
                                           f"{datetime.fromtimestamp(proxima).strftime('%H:%M')}.")
                    continue
                a_lanzar.append(p)
            if cambios:
                self._guardar()
        for p in a_lanzar:
            self._lanzar(p)
        if cambios or a_lanzar:
            self.s.emitir({"t": "programas"})

    def _apuntar(self, p: dict, ok: bool | None, texto: str):
        p["ultima"] = {"ts": round(time.time()), "ok": ok, "texto": texto[:300]}

    def ahora(self, id_: str) -> str | None:
        with self._lock:
            p = next((x for x in self.lista if x["id"] == id_), None)
        if not p:
            return "Ya no existe."
        return self._lanzar(p, a_mano=True)

    def _lanzar(self, p: dict, a_mano: bool = False) -> str | None:
        que = p["que"]
        nombre = p.get("nombre") or self._que_texto(que)
        quien = {"tipo": "local", "id": "pc", "nombre": "Programador"}
        p["_ultimo_intento"] = time.time()
        error = None
        try:
            if que["tipo"] == "tarea":
                error = self.s.nucleo.ejecutar_tarea_guardada(que["nombre"], origen=f"programada:{p['id']}")
            elif que["tipo"] == "macro":
                error = self.s.extras["macros"].reproducir(que["id"], quien=quien)
            else:
                texto = self.s.extras["acciones"].ejecutar(que["accion"], quien)
                with self._lock:
                    self._apuntar(p, True, texto)
                    self._guardar()
        except Exception as e:  # noqa: BLE001
            error = str(e)
        ocupado = error and ("en marcha" in error or "está usando el PC" in error or "reproduciendo" in error)
        with self._lock:
            if error and ocupado and not a_mano:
                p.setdefault("_reintentar_hasta", time.time() + REINTENTAR_DURANTE)
                if p.get("_avisado_ocupado") != p["_reintentar_hasta"]:
                    p["_avisado_ocupado"] = p["_reintentar_hasta"]
                    self.s.nucleo.log(f"⏰ «{nombre}» tocaba ahora, pero el PC está ocupado: lo intento cada minuto "
                                      "durante media hora.", "aviso")
            elif error:
                p.pop("_reintentar_hasta", None)
                self._apuntar(p, False, error)
            else:
                p.pop("_reintentar_hasta", None)
                if que["tipo"] != "accion":
                    self._apuntar(p, None, "En marcha…")
            self._guardar()
        if error and not (ocupado and not a_mano):
            self.s.nucleo.log(f"⏰ «{nombre}» no se pudo hacer: {error}", "aviso")
            if p.get("avisar") and "avisos" in self.s.extras:
                self.s.extras["avisos"].nuevo("programada", f"No se pudo: {nombre}", error, nivel="error")
        elif not error:
            self.s.nucleo.log(f"⏰ Programado: {nombre}" + (" (a mano)" if a_mano else ""))
        self.s.emitir({"t": "programas"})
        return error if error and (a_mano or not ocupado) else None

    def _al_evento(self, ev: dict):
        """Al terminar una tarea lanzada por el programador, apuntar cómo fue y avisar."""
        if ev.get("t") != "fin_tarea" or not str(ev.get("origen", "")).startswith("programada:"):
            return
        id_ = ev["origen"].split(":", 1)[1]
        with self._lock:
            p = next((x for x in self.lista if x["id"] == id_), None)
            if not p:
                return
            if ev.get("detenido"):
                self._apuntar(p, None, "Detenida a mano.")
            else:
                self._apuntar(p, bool(ev.get("ok")), ev.get("resumen") or ("Hecho" if ev.get("ok") else "No se completó"))
            self._guardar()
        self.s.emitir({"t": "programas"})
