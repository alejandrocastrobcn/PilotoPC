"""Acciones rápidas sobre el PC y los «botones rápidos» que las lanzan con un toque.

Tipos de acción (lo que hace un botón):
  {"tipo": "sistema", "id": "volumen_subir" | "bloquear" | "apagar" | …}   ver CATALOGO
  {"tipo": "atajo", "tecla": "s", "mods": ["ctrl"]}                       una combinación de teclas
  {"tipo": "texto", "texto": "…", "intro": false}                         escribir un texto
  {"tipo": "abrir", "destino": "https://… | C:\\ruta\\programa.exe | carpeta"}
  {"tipo": "tarea", "nombre": "…"}                                        una tarea guardada de la IA
  {"tipo": "macro", "id": "…"}                                            una macro grabada

El volumen exacto se lee y se cambia con la API de audio de Windows (IAudioEndpointVolume, por ctypes, sin
dependencias). Para probar fuera de Windows: PILOTOPC_SIMULAR_SISTEMA=1 (apagar, bloquear… solo se anotan).
"""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

from ..config import CARPETA_DATOS

ES_WINDOWS = sys.platform.startswith("win")
SIMULAR = os.environ.get("PILOTOPC_SIMULAR_SISTEMA") == "1"
MAX_BOTONES = 48

# id → (nombre, icono, grupo, confirmar)
CATALOGO: dict[str, tuple[str, str, str, bool]] = {
    "volumen_subir": ("Subir volumen", "volume-2", "sonido", False),
    "volumen_bajar": ("Bajar volumen", "volume-1", "sonido", False),
    "silencio": ("Silenciar", "volume-x", "sonido", False),
    "play_pausa": ("Reproducir / Pausa", "play", "sonido", False),
    "siguiente": ("Siguiente", "skip-forward", "sonido", False),
    "anterior": ("Anterior", "skip-back", "sonido", False),
    "escritorio": ("Ver el escritorio", "monitor", "ventanas", False),
    "cambiar_ventana": ("Cambiar de ventana", "app-window", "ventanas", False),
    "cerrar_ventana": ("Cerrar la ventana", "x", "ventanas", True),
    "explorador": ("Abrir el Explorador", "folder-open", "ventanas", False),
    "administrador": ("Administrador de tareas", "activity", "ventanas", False),
    "captura": ("Captura de pantalla", "camera", "ventanas", False),
    "apagar_pantalla": ("Apagar la pantalla", "monitor-off", "energia", False),
    "bloquear": ("Bloquear el PC", "lock", "energia", False),
    "suspender": ("Suspender", "moon", "energia", True),
    "reiniciar": ("Reiniciar", "rotate-ccw", "energia", True),
    "apagar": ("Apagar", "power", "energia", True),
    "cancelar_apagado": ("Cancelar el apagado", "circle-x", "energia", False),
    "cerrar_sesion": ("Cerrar sesión", "log-out", "energia", True),
}
# lo que se hace con teclas (necesita permiso de control)
TECLAS = {
    "volumen_subir": ("volumeup", []), "volumen_bajar": ("volumedown", []), "silencio": ("volumemute", []),
    "play_pausa": ("playpause", []), "siguiente": ("nexttrack", []), "anterior": ("prevtrack", []),
    "escritorio": ("d", ["win"]), "cambiar_ventana": ("tab", ["alt"]), "cerrar_ventana": ("f4", ["alt"]),
    "explorador": ("e", ["win"]), "administrador": ("esc", ["ctrl", "shift"]),
}
MULTIMEDIA = {"volumen_subir", "volumen_bajar", "silencio", "play_pausa", "siguiente", "anterior"}
COLORES = ("cian", "violeta", "verde", "ambar", "rosa", "rojo", "gris")
ICONO_VALIDO = re.compile(r"^[a-z0-9-]{1,32}$")
SEGUNDOS_APAGADO = 20          # margen para «Cancelar el apagado»

PREDETERMINADOS = [
    {"nombre": "Silenciar", "icono": "volume-x", "color": "gris", "accion": {"tipo": "sistema", "id": "silencio"}},
    {"nombre": "Bajar volumen", "icono": "volume-1", "color": "gris", "accion": {"tipo": "sistema", "id": "volumen_bajar"}},
    {"nombre": "Subir volumen", "icono": "volume-2", "color": "gris", "accion": {"tipo": "sistema", "id": "volumen_subir"}},
    {"nombre": "Play / Pausa", "icono": "play", "color": "cian", "accion": {"tipo": "sistema", "id": "play_pausa"}},
    {"nombre": "Siguiente", "icono": "skip-forward", "color": "cian", "accion": {"tipo": "sistema", "id": "siguiente"}},
    {"nombre": "Escritorio", "icono": "monitor", "color": "violeta", "accion": {"tipo": "sistema", "id": "escritorio"}},
    {"nombre": "Bloquear", "icono": "lock", "color": "ambar", "accion": {"tipo": "sistema", "id": "bloquear"}},
    {"nombre": "Apagar pantalla", "icono": "monitor-off", "color": "ambar", "accion": {"tipo": "sistema", "id": "apagar_pantalla"}},
]


class AccionError(Exception):
    pass


# ============================================================================== volumen ====
class _Volumen:
    """Volumen maestro de Windows por COM (IMMDeviceEnumerator → IAudioEndpointVolume), sin comtypes."""

    def __init__(self):
        self._sim = {"nivel": 50, "silencio": False}

    def _endpoint(self):
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

        def guid(s: str) -> GUID:
            import uuid
            u = uuid.UUID(s)
            g = GUID()
            ctypes.memmove(ctypes.byref(g), u.bytes_le, 16)
            return g

        ole = ctypes.OleDLL("ole32")
        try:
            ole.CoInitializeEx(None, 0x0)                  # COINIT_MULTITHREADED (S_FALSE si ya estaba: bien)
        except OSError:
            pass                                           # el hilo ya tenía otro modelo: sirve igual
        enum = ctypes.c_void_p()
        ole.CoCreateInstance(ctypes.byref(guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                             ctypes.byref(guid("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(enum))

        def metodo(obj, n, *tipos):
            vtabla = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *tipos)(vtabla[n])

        disp = ctypes.c_void_p()
        metodo(enum, 4, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(enum, 0, 1, ctypes.byref(disp))
        vol = ctypes.c_void_p()
        metodo(disp, 3, ctypes.POINTER(GUID), wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
            disp, ctypes.byref(guid("5CDF2C82-841E-4546-9722-0CF74078229A")), 23, None, ctypes.byref(vol))
        for o in (disp, enum):
            metodo(o, 2)(o)                                # Release
        return vol, metodo

    def leer(self) -> dict | None:
        if SIMULAR:
            return dict(self._sim)
        if not ES_WINDOWS:
            return None
        import ctypes
        vol, metodo = self._endpoint()
        try:
            nivel = ctypes.c_float()
            mudo = ctypes.c_int()
            metodo(vol, 9, ctypes.POINTER(ctypes.c_float))(vol, ctypes.byref(nivel))
            metodo(vol, 15, ctypes.POINTER(ctypes.c_int))(vol, ctypes.byref(mudo))
            return {"nivel": round(nivel.value * 100), "silencio": bool(mudo.value)}
        finally:
            metodo(vol, 2)(vol)

    def poner(self, nivel: int | None = None, silencio: bool | None = None) -> dict | None:
        if SIMULAR:
            if nivel is not None:
                self._sim["nivel"] = max(0, min(100, int(nivel)))
            if silencio is not None:
                self._sim["silencio"] = bool(silencio)
            return dict(self._sim)
        if not ES_WINDOWS:
            return None
        import ctypes
        vol, metodo = self._endpoint()
        try:
            if nivel is not None:
                metodo(vol, 7, ctypes.c_float, ctypes.c_void_p)(vol, max(0, min(100, int(nivel))) / 100, None)
            if silencio is not None:
                metodo(vol, 14, ctypes.c_int, ctypes.c_void_p)(vol, int(bool(silencio)), None)
        finally:
            metodo(vol, 2)(vol)
        return self.leer()


# ============================================================================= servicio ====
class Acciones:
    def __init__(self, servidor, archivo: Path | None = None):
        self.s = servidor
        self.archivo = Path(archivo or CARPETA_DATOS / "botones.json")
        self._lock = threading.Lock()
        self.volumen = _Volumen()
        self.apagado_pendiente: float = 0           # hora a la que se apagará/reiniciará (para cancelarlo)
        self.botones = self._cargar()
        servidor.extras["acciones"] = self

    # ------------------------------------------------------------------ botones ----
    def _cargar(self) -> list[dict]:
        try:
            datos = json.loads(self.archivo.read_text(encoding="utf-8"))
            if isinstance(datos.get("botones"), list):
                return [b for b in (self._limpiar(b) for b in datos["botones"]) if b]
        except (OSError, ValueError, AccionError):
            pass
        return [{"id": secrets.token_hex(4), **b} for b in PREDETERMINADOS]

    def _guardar(self):
        try:
            self.archivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.archivo.with_suffix(".tmp")
            tmp.write_text(json.dumps({"botones": self.botones}, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.archivo)
        except OSError:
            pass

    def poner_botones(self, lista) -> list[dict]:
        """Sustituye la lista entera (crear, editar, borrar y ordenar son lo mismo)."""
        if not isinstance(lista, list) or len(lista) > MAX_BOTONES:
            raise AccionError(f"Como mucho {MAX_BOTONES} botones.")
        limpios = []
        for b in lista:
            limpio = self._limpiar(b)
            if limpio:
                limpios.append(limpio)
        ids = [b["id"] for b in limpios]
        if len(ids) != len(set(ids)):
            for b in limpios:
                b["id"] = secrets.token_hex(4)
        with self._lock:
            self.botones = limpios
            self._guardar()
        self.s.emitir({"t": "botones"})
        return self.botones

    def restablecer(self) -> list[dict]:
        return self.poner_botones([dict(b) for b in PREDETERMINADOS])

    @staticmethod
    def _limpiar(b) -> dict | None:
        if not isinstance(b, dict):
            return None
        nombre = str(b.get("nombre", "")).strip()[:40]
        if not nombre:
            raise AccionError("Cada botón necesita un nombre.")
        icono = str(b.get("icono") or "zap")
        color = b.get("color") if b.get("color") in COLORES else "cian"
        id_ = str(b.get("id") or "")
        return {"id": id_ if re.fullmatch(r"[a-f0-9]{8}", id_) else secrets.token_hex(4), "nombre": nombre,
                "icono": icono if ICONO_VALIDO.match(icono) else "zap", "color": color,
                "accion": limpiar_accion(b.get("accion"))}

    def boton(self, id_: str) -> dict | None:
        return next((b for b in self.botones if b["id"] == id_), None)

    # ------------------------------------------------------------------ ejecutar ----
    def ejecutar(self, accion: dict, quien: dict) -> str:
        """Hace la acción. Devuelve un texto corto para el aviso («Volumen al 40 %»). Lanza AccionError."""
        a = limpiar_accion(accion)
        local = quien.get("tipo") == "local"
        control = local or bool(self.s.nucleo.cfg["remoto"].get("permitir_control", True))
        tipo = a["tipo"]
        if tipo in ("atajo", "texto", "abrir", "macro") and not control:
            raise AccionError("El PC no deja usar su ratón ni su teclado desde otros dispositivos.")
        quien_txt = "" if local else f" (desde «{quien.get('nombre', '')}»)"
        if tipo == "sistema":
            return self._sistema(a["id"], control, quien_txt)
        if tipo == "atajo":
            self._teclas(a["tecla"], a["mods"])
            return "Hecho"
        if tipo == "texto":
            self._entrada({"t": "texto", "texto": a["texto"]})
            if a.get("intro"):
                self._teclas("enter", [])
            return "Escrito"
        if tipo == "abrir":
            self._abrir(a["destino"])
            self.s.nucleo.log(f"🚀 Abriendo {a['destino']}{quien_txt}")
            return "Abierto"
        if tipo == "tarea":
            error = self.s.nucleo.ejecutar_tarea_guardada(a["nombre"], origen=f"boton{quien_txt}")
            if error:
                raise AccionError(error)
            return "Tarea en marcha"
        if tipo == "macro":
            macros = self.s.extras.get("macros")
            if not macros:
                raise AccionError("Las macros no están disponibles.")
            error = macros.reproducir(a["id"], quien=quien)
            if error:
                raise AccionError(error)
            return "Macro en marcha"
        raise AccionError("Acción desconocida.")

    def _entrada(self, orden: dict):
        pantalla = self.s.extras.get("pantalla")
        if pantalla is None:
            raise AccionError("El teclado del PC no está disponible.")
        pantalla.entrada.poner("acciones", orden, None)

    def _teclas(self, tecla: str, mods: list[str]):
        self._entrada({"t": "tecla", "tecla": tecla, "mods": mods})

    def _sistema(self, id_: str, control: bool, quien_txt: str) -> str:
        nombre = CATALOGO[id_][0]
        log = self.s.nucleo.log
        if id_ in MULTIMEDIA:
            if id_ in ("volumen_subir", "volumen_bajar", "silencio"):
                try:
                    v = self.volumen.leer()
                except Exception:  # noqa: BLE001
                    v = None
                if v is not None:
                    if id_ == "silencio":
                        v = self.volumen.poner(silencio=not v["silencio"])
                        return "Sin sonido" if v["silencio"] else f"Sonido al {v['nivel']} %"
                    v = self.volumen.poner(nivel=v["nivel"] + (6 if id_ == "volumen_subir" else -6), silencio=False)
                    return f"Volumen al {v['nivel']} %"
            self._teclas(*TECLAS[id_])
            return nombre
        if id_ in TECLAS:
            if not control:
                raise AccionError("El PC no deja usar su teclado desde otros dispositivos.")
            self._teclas(*TECLAS[id_])
            return nombre
        if id_ == "captura":
            return self._captura()
        if SIMULAR:
            log(f"🧪 (simulado) {nombre}{quien_txt}")
            if id_ in ("apagar", "reiniciar"):
                self.apagado_pendiente = time.time() + SEGUNDOS_APAGADO
            elif id_ == "cancelar_apagado":
                self.apagado_pendiente = 0
            return nombre
        if not ES_WINDOWS:
            raise AccionError("Esto solo se puede hacer en Windows.")
        import ctypes
        log(f"⚡ {nombre}{quien_txt}")
        if id_ == "bloquear":
            if not ctypes.windll.user32.LockWorkStation():
                raise AccionError("Windows no dejó bloquear el PC.")
        elif id_ == "apagar_pantalla":
            ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)     # SC_MONITORPOWER: apagar
        elif id_ == "suspender":
            threading.Timer(1.5, lambda: ctypes.windll.powrprof.SetSuspendState(0, 1, 0)).start()
        elif id_ in ("apagar", "reiniciar"):
            letra = "/s" if id_ == "apagar" else "/r"
            texto = "PilotoPC: " + ("apagado" if id_ == "apagar" else "reinicio") + " pedido" + (quien_txt or " desde la app")
            subprocess.run(["shutdown", letra, "/t", str(SEGUNDOS_APAGADO), "/c", texto[:120]], check=True,
                           creationflags=0x08000000)
            self.apagado_pendiente = time.time() + SEGUNDOS_APAGADO
            return f"{nombre} en {SEGUNDOS_APAGADO} s"
        elif id_ == "cancelar_apagado":
            r = subprocess.run(["shutdown", "/a"], creationflags=0x08000000)
            self.apagado_pendiente = 0
            if r.returncode != 0:
                raise AccionError("No había ningún apagado pendiente.")
        elif id_ == "cerrar_sesion":
            threading.Timer(1.5, lambda: subprocess.run(["shutdown", "/l"], creationflags=0x08000000)).start()
        return nombre

    def _captura(self) -> str:
        """Guarda una captura de toda la pantalla en Imágenes › PilotoPC."""
        from ..util import abrir_mss
        from PIL import Image
        destino = carpeta_imagenes() / "PilotoPC"
        destino.mkdir(parents=True, exist_ok=True)
        archivo = destino / time.strftime("Captura %Y-%m-%d %H.%M.%S.png")
        with abrir_mss() as m:
            g = m.grab(m.monitors[0])
            Image.frombytes("RGB", g.size, g.rgb).save(archivo)
        self.s.nucleo.log(f"📸 Captura guardada en {archivo}")
        return "Guardada en Imágenes › PilotoPC"

    def _abrir(self, destino: str):
        if SIMULAR:
            return
        try:
            if ES_WINDOWS:
                os.startfile(destino)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", destino], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            raise AccionError(f"No pude abrir «{destino}»: {e.strerror or e}") from None


def carpeta_imagenes() -> Path:
    from .archivos import carpeta_conocida
    return carpeta_conocida("imagenes") or Path.home() / "Pictures"


def limpiar_accion(a) -> dict:
    """Valida una acción (lista blanca). Lanza AccionError si no vale."""
    if not isinstance(a, dict):
        raise AccionError("Falta la acción del botón.")
    tipo = a.get("tipo")
    if tipo == "sistema":
        if a.get("id") not in CATALOGO:
            raise AccionError("Acción del sistema desconocida.")
        return {"tipo": "sistema", "id": a["id"]}
    if tipo == "atajo":
        from ..pantalla.entrada import MODIFICADORES, VK
        tecla = str(a.get("tecla") or "")
        tecla = tecla if len(tecla) == 1 else tecla.lower()
        if not tecla or (len(tecla) > 1 and tecla not in VK):
            raise AccionError("Elige la tecla del atajo.")
        mods = [m for m in MODIFICADORES if m in (a.get("mods") or [])]
        return {"tipo": "atajo", "tecla": tecla, "mods": mods}
    if tipo == "texto":
        texto = str(a.get("texto") or "")[:2000]
        if not texto:
            raise AccionError("Escribe el texto.")
        return {"tipo": "texto", "texto": texto, "intro": bool(a.get("intro"))}
    if tipo == "abrir":
        destino = str(a.get("destino") or "").strip()[:500]
        if not destino or "\x00" in destino:
            raise AccionError("Escribe qué hay que abrir (una web, un programa o una carpeta).")
        if re.match(r"^[a-z][a-z0-9+.-]*:", destino, re.I) and not re.match(r"^(https?|mailto|ms-settings|spotify|steam):|^[a-z]:[\\/]", destino, re.I):
            raise AccionError("Solo se pueden abrir webs (https://…), programas, carpetas o archivos.")
        return {"tipo": "abrir", "destino": destino}
    if tipo == "tarea":
        nombre = str(a.get("nombre") or "").strip()[:80]
        if not nombre:
            raise AccionError("Elige la tarea.")
        return {"tipo": "tarea", "nombre": nombre}
    if tipo == "macro":
        id_ = str(a.get("id") or "")
        if not re.fullmatch(r"[a-f0-9]{8,16}", id_):
            raise AccionError("Elige la macro.")
        return {"tipo": "macro", "id": id_}
    raise AccionError("Tipo de acción desconocido.")


def catalogo() -> list[dict]:
    return [{"id": k, "nombre": v[0], "icono": v[1], "grupo": v[2], "confirmar": v[3]} for k, v in CATALOGO.items()]
