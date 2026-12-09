"""Macros: grabar lo que haces con el ratón y el teclado y repetirlo cuando quieras.

Se graba de dos formas:
  · en el propio PC (ratón y teclado de verdad): la ventana de PilotoPC se aparta y se termina con la tecla de
    parar (F12 por defecto);
  · desde la pantalla remota del móvil: se graba lo que mandas con el dedo y la barra de teclas.

Cada paso guarda la espera desde el anterior (`d`, ms) y, si tiene posición, el monitor (`m`) y la posición
relativa dentro de él (`x`, `y` de 0 a 1): si cambia la resolución, la macro sigue acertando.

Al reproducir se usa el mismo motor de ratón/teclado que la pantalla remota. Mientras suena una macro la IA no
puede empezar (y al revés). Se para con la tecla de parar, con «Detener» o desde el móvil.
"""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
from pathlib import Path

from ..config import CARPETA_DATOS

MAX_PASOS = 20000
MAX_MACROS = 200
TIPOS = {"mover", "rel", "boton", "clic", "rueda", "tecla", "tecla_abajo", "tecla_arriba", "texto", "esperar"}
CAMPOS = {"mover": ("x", "y"), "rel": ("dx", "dy"), "boton": ("b", "abajo", "x", "y"), "clic": ("b", "n", "x", "y"),
          "rueda": ("dy", "dx", "x", "y"), "tecla": ("tecla", "mods"), "tecla_abajo": ("tecla",),
          "tecla_arriba": ("tecla",), "texto": ("texto",), "esperar": ()}
NOMBRES_PYNPUT = {
    "enter": "enter", "esc": "esc", "tab": "tab", "backspace": "backspace", "space": "space", "delete": "delete",
    "insert": "insert", "home": "home", "end": "end", "page_up": "pageup", "page_down": "pagedown", "left": "left",
    "up": "up", "right": "right", "down": "down", "shift": "shift", "shift_l": "shift", "shift_r": "shift",
    "ctrl": "ctrl", "ctrl_l": "ctrl", "ctrl_r": "ctrl", "alt": "alt", "alt_l": "alt", "alt_r": "altgr",
    "alt_gr": "altgr", "cmd": "win", "cmd_l": "win", "cmd_r": "win", "menu": "menu", "print_screen": "printscreen",
    "caps_lock": "capslock", "num_lock": "numlock", "media_volume_up": "volumeup", "media_volume_down": "volumedown",
    "media_volume_mute": "volumemute", "media_play_pause": "playpause", "media_next": "nexttrack",
    "media_previous": "prevtrack", **{f"f{i}": f"f{i}" for i in range(1, 25)},
}


class MacroError(Exception):
    pass


def _num(v, minimo, maximo, entero=False):
    try:
        n = float(v)
    except (TypeError, ValueError):
        raise MacroError("Paso con un número no válido.") from None
    if n != n:
        raise MacroError("Paso con un número no válido.")
    n = max(minimo, min(maximo, n))
    return int(round(n)) if entero else round(n, 5)


def limpiar_paso(p) -> dict:
    """Valida un paso (lista blanca)."""
    from ..pantalla.entrada import BOTONES, MODIFICADORES, VK
    if not isinstance(p, dict) or p.get("t") not in TIPOS:
        raise MacroError("Paso desconocido.")
    t = p["t"]
    r = {"t": t, "d": _num(p.get("d", 0), 0, 3_600_000, entero=True)}
    if "x" in CAMPOS[t] and "x" in p and "y" in p:
        r["x"], r["y"] = _num(p["x"], 0, 1), _num(p["y"], 0, 1)
        r["m"] = _num(p.get("m", 1), 1, 16, entero=True)
    elif t == "mover":
        raise MacroError("Falta la posición del ratón.")
    if t == "rel":
        r["dx"], r["dy"] = _num(p.get("dx", 0), -2000, 2000, True), _num(p.get("dy", 0), -2000, 2000, True)
    elif t in ("boton", "clic"):
        r["b"] = p.get("b") if p.get("b") in BOTONES else "izq"
        if t == "boton":
            r["abajo"] = bool(p.get("abajo"))
        else:
            r["n"] = _num(p.get("n", 1), 1, 3, True)
    elif t == "rueda":
        r["dy"], r["dx"] = _num(p.get("dy", 0), -2400, 2400, True), _num(p.get("dx", 0), -2400, 2400, True)
    elif t in ("tecla", "tecla_abajo", "tecla_arriba"):
        tecla = str(p.get("tecla") or "")
        tecla = tecla if len(tecla) == 1 else tecla.lower()
        if not tecla or (len(tecla) > 1 and tecla not in VK):
            raise MacroError(f"Tecla desconocida: {tecla[:20]}")
        r["tecla"] = tecla
        if t == "tecla":
            r["mods"] = [m for m in MODIFICADORES if m in (p.get("mods") or [])]
    elif t == "texto":
        r["texto"] = str(p.get("texto") or "")[:2000]
        if not r["texto"]:
            raise MacroError("Un paso de texto está vacío.")
    return r


def duracion(pasos: list[dict]) -> int:
    return sum(p.get("d", 0) for p in pasos)


# ============================================================================== grabación ====
class Grabacion:
    """Va apuntando órdenes (las de la pantalla remota o las del ratón/teclado del PC)."""

    def __init__(self, origen: str, de: dict):
        self.origen = origen
        self.de = de
        self.pasos: list[dict] = []
        self.ultimo = time.perf_counter()
        self.inicio = self.ultimo
        self.lleno = False
        self._lock = threading.Lock()

    def anotar(self, o: dict, mon: dict | None):
        ahora = time.perf_counter()
        t = o.get("t")
        if t not in TIPOS or t == "esperar":
            return
        p = {"t": t}
        for k in CAMPOS[t]:
            if k in o:
                p[k] = o[k]
        if "x" in p and mon:
            p["m"] = mon["n"]
        try:
            p = limpiar_paso(p)
        except MacroError:
            return
        with self._lock:
            if len(self.pasos) >= MAX_PASOS:
                self.lleno = True
                return
            previo = self.pasos[-1] if self.pasos else None
            if t == "mover" and previo and previo["t"] == "mover" and (ahora - self.ultimo) < 0.033:
                previo.update(x=p["x"], y=p["y"], m=p["m"])       # a 30 por segundo basta
                return
            p["d"] = round((ahora - self.ultimo) * 1000)
            self.ultimo = ahora
            self.pasos.append(p)

    def terminar(self) -> dict:
        with self._lock:
            pasos = list(self.pasos)
        if pasos:
            pasos[0]["d"] = min(pasos[0]["d"], 300)               # no empezar con una espera larga
        return {"pasos": pasos, "duracion": duracion(pasos), "origen": self.origen}


class _GrabadorPC:
    """Ratón y teclado reales del PC (pynput). Termina con la tecla de parar."""

    def __init__(self, macros: "Macros", tecla_fin: str, al_terminar):
        from ..pantalla.captura import monitores
        self.g = Grabacion("pc", {"tipo": "local", "nombre": "Este PC"})
        self.monitores = monitores()
        self.tecla_fin = tecla_fin.lower()
        self.al_terminar = al_terminar
        self._raton = None
        self._teclado = None
        self._fin = False

    def _mon(self, x, y) -> tuple[dict | None, float, float]:
        for m in self.monitores:
            if m["x"] <= x < m["x"] + m["ancho"] and m["y"] <= y < m["y"] + m["alto"]:
                return m, (x - m["x"]) / max(1, m["ancho"] - 1), (y - m["y"]) / max(1, m["alto"] - 1)
        m = self.monitores[0] if self.monitores else None
        return m, 0.5, 0.5

    def iniciar(self):
        from pynput import keyboard, mouse
        botones = {mouse.Button.left: "izq", mouse.Button.right: "der", mouse.Button.middle: "med"}

        def mover(x, y):
            m, nx, ny = self._mon(x, y)
            self.g.anotar({"t": "mover", "x": nx, "y": ny}, m)

        def clic(x, y, boton, abajo):
            m, nx, ny = self._mon(x, y)
            self.g.anotar({"t": "boton", "b": botones.get(boton, "izq"), "abajo": abajo, "x": nx, "y": ny}, m)

        def rueda(x, y, dx, dy):
            m, nx, ny = self._mon(x, y)
            self.g.anotar({"t": "rueda", "dx": int(dx * 120), "dy": int(dy * 120), "x": nx, "y": ny}, m)

        def nombre(k) -> str | None:
            if isinstance(k, keyboard.Key):
                return NOMBRES_PYNPUT.get(k.name)
            vk = getattr(k, "vk", None)
            if vk is not None and (0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A):
                return chr(vk).lower()                             # con Ctrl pulsado, char sería un código raro
            ch = getattr(k, "char", None)
            return ch if ch and len(ch) == 1 and ch.isprintable() else None

        abajo: dict[str, float] = {}       # tecla → cuándo se pulsó (Ctrl izq./der. llegan como la misma)

        def pulsa(k):
            n = nombre(k)
            if n == self.tecla_fin:
                self.parar()
                return False
            if n:
                ahora = time.monotonic()
                if ahora - abajo.get(n, -1.0) < 0.03:    # el mismo pulso repetido (p. ej. Ctrl en X11): una vez basta
                    return
                abajo[n] = ahora                         # (la autorrepetición de una tecla mantenida sí se guarda)
                self.g.anotar({"t": "tecla_abajo", "tecla": n}, None)

        def suelta(k):
            n = nombre(k)
            if n and n != self.tecla_fin and abajo.pop(n, None) is not None:
                self.g.anotar({"t": "tecla_arriba", "tecla": n}, None)

        self._raton = mouse.Listener(on_move=mover, on_click=clic, on_scroll=rueda)
        self._teclado = keyboard.Listener(on_press=pulsa, on_release=suelta)
        self._raton.daemon = self._teclado.daemon = True
        self._raton.start()
        self._teclado.start()

    def parar(self):
        if self._fin:
            return
        self._fin = True
        for l in (self._raton, self._teclado):
            try:
                l.stop()
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=self.al_terminar, args=(self.g,), daemon=True).start()


# ================================================================================ servicio ====
class Macros:
    def __init__(self, servidor, archivo: Path | None = None):
        self.s = servidor
        self.archivo = Path(archivo or CARPETA_DATOS / "macros.json")
        self._lock = threading.Lock()
        self.lista: list[dict] = self._cargar()
        self.pendientes: dict[str, dict] = {}       # grabaciones terminadas esperando nombre
        self.grabador: _GrabadorPC | None = None
        self.sonando: dict | None = None            # {id, nombre, paso, total, rep, reps}
        self._parar = threading.Event()
        self._hilo: threading.Thread | None = None
        self._tecla = None
        servidor.extras["macros"] = self

    # ---------------------------------------------------------------- guardar ----
    def _cargar(self) -> list[dict]:
        try:
            datos = json.loads(self.archivo.read_text(encoding="utf-8"))
            return [m for m in datos.get("macros", []) if isinstance(m, dict) and m.get("id") and isinstance(m.get("pasos"), list)]
        except (OSError, ValueError):
            return []

    def _guardar(self):
        try:
            self.archivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.archivo.with_suffix(".tmp")
            tmp.write_text(json.dumps({"macros": self.lista}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            tmp.replace(self.archivo)
        except OSError:
            pass

    @staticmethod
    def resumen(m: dict) -> dict:
        return {k: m.get(k) for k in ("id", "nombre", "creada", "origen", "velocidad", "repeticiones", "duracion")} | {
            "n_pasos": len(m.get("pasos", []))}

    def todas(self) -> list[dict]:
        with self._lock:
            return [self.resumen(m) for m in self.lista]

    def buscar(self, id_: str) -> dict | None:
        with self._lock:
            return next((m for m in self.lista if m["id"] == id_), None)

    def crear(self, nombre: str, pasos: list | None = None, grabacion: str | None = None, quien: dict | None = None) -> dict:
        nombre = str(nombre or "").strip()[:80]
        if not nombre:
            raise MacroError("Ponle un nombre a la macro.")
        origen = "manual"
        if grabacion:
            g = self.pendientes.pop(grabacion, None)
            if not g:
                raise MacroError("Esa grabación ya no está (pasaron más de 30 minutos). Vuelve a grabar.")
            pasos, origen = g["pasos"], g["origen"]
        limpios = [limpiar_paso(p) for p in (pasos or [])][:MAX_PASOS]
        if not limpios:
            raise MacroError("La macro no tiene ningún paso.")
        with self._lock:
            if len(self.lista) >= MAX_MACROS:
                raise MacroError(f"Como mucho {MAX_MACROS} macros.")
            m = {"id": secrets.token_hex(6), "nombre": nombre, "creada": round(time.time()), "origen": origen,
                 "velocidad": 1.0, "repeticiones": 1, "pasos": limpios, "duracion": duracion(limpios)}
            self.lista.append(m)
            self._guardar()
        self.s.emitir({"t": "macros"})
        self.s.nucleo.log(f"🎬 Macro guardada: «{nombre}» ({len(limpios)} pasos, {m['duracion'] / 1000:.1f} s)")
        return self.resumen(m)

    def editar(self, id_: str, cambios: dict) -> dict:
        with self._lock:
            m = next((x for x in self.lista if x["id"] == id_), None)
            if not m:
                raise MacroError("Esa macro ya no existe.")
            if "nombre" in cambios:
                n = str(cambios["nombre"] or "").strip()[:80]
                if not n:
                    raise MacroError("Ponle un nombre a la macro.")
                m["nombre"] = n
            if "velocidad" in cambios:
                m["velocidad"] = _num(cambios["velocidad"], 0.25, 8)
            if "repeticiones" in cambios:
                m["repeticiones"] = _num(cambios["repeticiones"], 0, 10000, True)
            if "pasos" in cambios:
                pasos = [limpiar_paso(p) for p in (cambios["pasos"] or [])][:MAX_PASOS]
                if not pasos:
                    raise MacroError("La macro no tiene ningún paso.")
                m["pasos"], m["duracion"] = pasos, duracion(pasos)
            self._guardar()
            res = self.resumen(m)
        self.s.emitir({"t": "macros"})
        return res

    def borrar(self, id_: str) -> bool:
        with self._lock:
            antes = len(self.lista)
            self.lista = [m for m in self.lista if m["id"] != id_]
            if len(self.lista) == antes:
                return False
            self._guardar()
        self.s.emitir({"t": "macros"})
        return True

    # ---------------------------------------------------------------- grabar ----
    def guardar_pendiente(self, g: Grabacion) -> dict:
        datos = g.terminar()
        ahora = time.time()
        for k in [k for k, v in self.pendientes.items() if ahora - v["ts"] > 1800]:
            del self.pendientes[k]
        gid = secrets.token_hex(6)
        self.pendientes[gid] = {**datos, "ts": ahora, "de": g.de.get("id")}
        return {"id": gid, "pasos": len(datos["pasos"]), "segundos": round(datos["duracion"] / 1000, 1),
                "origen": datos["origen"], "lleno": g.lleno}

    def grabar_en_pc(self, cuenta: int = 3) -> str | None:
        """Graba el ratón y el teclado del PC. Devuelve un error o None."""
        if self.grabador or self.sonando:
            return "Ya hay una grabación o una macro en marcha."
        if self.s.nucleo.ocupado:
            return "Espera a que termine la tarea de la IA."
        tecla = str(self.s.nucleo.cfg["general"].get("tecla_parar", "f12")).lower()

        def empezar():
            for n in range(cuenta, 0, -1):
                self.s.emitir({"t": "grabacion", "estado": "cuenta", "n": n, "donde": "pc"})
                time.sleep(1)
            shell = self.s.shell
            if shell:
                shell.apartar_ventana_durante_tarea()
                if getattr(shell, "bandeja", None):
                    shell.bandeja.avisar(f"Grabando una macro. Pulsa {tecla.upper()} para terminar.", "PilotoPC · grabando")
            try:
                self.grabador = _GrabadorPC(self, tecla, self._fin_grabacion_pc)
                self.grabador.iniciar()
            except Exception as e:  # noqa: BLE001
                self.grabador = None
                self.s.emitir({"t": "grabacion", "estado": "error", "error": f"No puedo grabar en este PC: {e}"})
                if shell:
                    shell.devolver_ventana()
                return
            self.s.nucleo.log(f"⏺ Grabando una macro en el PC. Pulsa {tecla.upper()} para terminar.")
            self.s.emitir({"t": "grabacion", "estado": "grabando", "donde": "pc", "tecla": tecla})

        threading.Thread(target=empezar, name="macro-grabar", daemon=True).start()
        return None

    def parar_grabacion_pc(self) -> bool:
        if not self.grabador:
            return False
        self.grabador.parar()
        return True

    def _fin_grabacion_pc(self, g: Grabacion):
        self.grabador = None
        if self.s.shell:
            self.s.shell.devolver_ventana()
        info = self.guardar_pendiente(g)
        self.s.nucleo.log(f"⏹ Grabación terminada: {info['pasos']} pasos, {info['segundos']} s.")
        self.s.emitir({"t": "grabacion", "estado": "lista", "donde": "pc", **info})

    # ------------------------------------------------------------- reproducir ----
    def reproducir(self, id_: str, quien: dict, velocidad: float | None = None, repeticiones: int | None = None) -> str | None:
        """Lanza una macro en segundo plano. Devuelve un error o None."""
        m = self.buscar(id_)
        if not m:
            return "Esa macro ya no existe."
        if quien.get("tipo") != "local" and not self.s.nucleo.cfg["remoto"].get("permitir_control", True):
            return "El PC no deja usar su ratón ni su teclado desde otros dispositivos."
        pantalla = self.s.extras.get("pantalla")
        if pantalla is None:
            return "El ratón y el teclado del PC no están disponibles."
        n = self.s.nucleo
        with self._lock:
            if self.sonando or self.grabador:
                return "Ya hay una macro en marcha."
            if n.ocupado:
                return "La IA está usando el PC. Espera a que termine."
            if n.bloqueo:
                return n.bloqueo
            vel = _num(velocidad if velocidad is not None else m.get("velocidad", 1.0), 0.25, 8)
            reps = _num(repeticiones if repeticiones is not None else m.get("repeticiones", 1), 0, 10000, True)
            self.sonando = {"id": m["id"], "nombre": m["nombre"], "paso": 0, "total": len(m["pasos"]), "rep": 1,
                            "reps": reps, "velocidad": vel, "inicio": time.time()}
            n.bloqueo = f"Se está reproduciendo la macro «{m['nombre']}». Detenla para usar la IA."
        self._parar.clear()
        quien_txt = "" if quien.get("tipo") == "local" else f" (desde «{quien.get('nombre', '')}»)"
        n.log(f"▶ Macro «{m['nombre']}»{quien_txt}" + (f" ×{reps}" if reps != 1 else "") + (f" a {vel:g}×" if vel != 1 else ""))
        self._hilo = threading.Thread(target=self._correr, args=(m, vel, reps, pantalla), name="macro", daemon=True)
        self._hilo.start()
        return None

    def detener(self) -> bool:
        if not self.sonando:
            return False
        self._parar.set()
        return True

    def _vigilar_tecla(self):
        try:
            from pynput import keyboard
        except Exception:  # noqa: BLE001
            return
        nombre = str(self.s.nucleo.cfg["general"].get("tecla_parar", "f12")).lower()
        objetivo = getattr(keyboard.Key, nombre, None) or keyboard.KeyCode.from_char(nombre[:1])

        def pulsa(k):
            if k == objetivo:
                self._parar.set()
        try:
            self._tecla = keyboard.Listener(on_press=pulsa)
            self._tecla.daemon = True
            self._tecla.start()
        except Exception:  # noqa: BLE001
            self._tecla = None

    def _correr(self, m: dict, vel: float, reps: int, pantalla):
        from ..pantalla.captura import monitores
        entrada = pantalla.entrada
        mons = {x["n"]: x for x in monitores()}
        principal = next((x for x in mons.values() if x.get("principal")), next(iter(mons.values()), None))
        self._vigilar_tecla()
        ok, ultimo_aviso = True, 0.0
        try:
            rep = 0
            while reps <= 0 or rep < reps:
                rep += 1
                for i, p in enumerate(m["pasos"]):
                    espera = p.get("d", 0) / 1000 / vel
                    if espera > 0 and self._parar.wait(min(espera, 3600)):
                        break
                    if self._parar.is_set():
                        break
                    if p["t"] != "esperar":
                        orden = {k: v for k, v in p.items() if k not in ("d", "m")}
                        entrada.poner("macro", orden, mons.get(p.get("m", 1), principal))
                    self.sonando.update(paso=i + 1, rep=rep)
                    if time.time() - ultimo_aviso > 0.3:
                        ultimo_aviso = time.time()
                        self.s.emitir({"t": "macro", "estado": "sonando", **self.sonando})
                if self._parar.is_set():
                    break
                if reps <= 0 or rep < reps:
                    self._parar.wait(0.3)
        except Exception as e:  # noqa: BLE001
            ok = False
            self.s.nucleo.log(f"❌ La macro falló: {e}", "error")
        finally:
            entrada.soltar("macro")
            if self._tecla:
                try:
                    self._tecla.stop()
                except Exception:  # noqa: BLE001
                    pass
                self._tecla = None
            detenida = self._parar.is_set()
            info = dict(self.sonando or {})
            with self._lock:
                self.sonando = None
                if self.s.nucleo.bloqueo and self.s.nucleo.bloqueo.startswith("Se está reproduciendo la macro"):
                    self.s.nucleo.bloqueo = None
            self.s.nucleo.log(("■ Macro detenida" if detenida else "✅ Macro terminada") + f": «{m['nombre']}»",
                              "aviso" if detenida else "resultado")
            self.s.emitir({"t": "macro", "estado": "fin", "ok": ok, "detenida": detenida, **info})
            self.s.emitir({"t": "estado", **self.s.nucleo.estado()})


def nombre_valido(texto: str) -> bool:
    return bool(re.fullmatch(r"[a-f0-9]{12}", texto or ""))
