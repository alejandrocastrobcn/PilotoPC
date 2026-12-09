"""Pasar archivos entre el PC y el móvil (o el navegador de otro ordenador).

- Explorador: solo dentro de las carpetas personales (Escritorio, Documentos, Descargas, Imágenes, Música,
  Vídeos y la carpeta personal). «Todo el PC» (las unidades enteras) solo se puede encender desde el propio PC.
- Bajar: el dispositivo pide un enlace (`POST /api/archivos/enlace`) que vale 10 minutos y lleva la llave
  dentro de la propia dirección, para que el navegador lo descargue con su gestor normal (reanudable).
- Subir: por trozos de 4 MB (`/api/archivos/subida`), reanudable si se corta, y cabe por el túnel (que no deja
  peticiones de más de 100 MB). Se escribe en «archivo.pilotopc-parte» y al terminar se renombra sin pisar
  nada («foto (2).jpg»).
- «Enviar al móvil»: el PC deja un archivo preparado y el móvil recibe un aviso para descargarlo.
- Borrar = a la Papelera (se puede recuperar).
"""
from __future__ import annotations

import io
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from ..config import CARPETA_DATOS, CARPETA_RECIBIDOS

ES_WINDOWS = sys.platform.startswith("win")
TROZO = 4 * 1024 * 1024
MAX_TROZO = 8 * 1024 * 1024
ENLACE_VALE = 600              # s
MAX_LISTADO = 3000
IMAGENES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".tif", ".tiff"}
PARTE = ".pilotopc-parte"
NOMBRES_RESERVADOS = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}

CONOCIDAS = {   # id → (nombre, icono, FOLDERID de Windows, carpeta xdg, carpeta por defecto)
    "escritorio": ("Escritorio", "monitor", "B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "DESKTOP", "Desktop"),
    "documentos": ("Documentos", "file-text", "FDD39AD0-238F-46AF-ADB4-6C85480369C7", "DOCUMENTS", "Documents"),
    "descargas": ("Descargas", "download", "374DE290-123F-4565-9164-39C4925E467B", "DOWNLOAD", "Downloads"),
    "imagenes": ("Imágenes", "image", "33E28130-4E1E-4676-835A-98395C3BC3BB", "PICTURES", "Pictures"),
    "musica": ("Música", "music", "4BD8D571-6D19-48D3-BE97-422220080E43", "MUSIC", "Music"),
    "videos": ("Vídeos", "video", "18989B1D-99B5-455B-841C-AB7C74E4DDFC", "VIDEOS", "Videos"),
}


class ArchivoError(Exception):
    def __init__(self, texto: str, estado: int = 400):
        super().__init__(texto)
        self.estado = estado


# ===================================================================== carpetas del sistema ====
def carpeta_conocida(id_: str) -> Path | None:
    """La ruta real (en Windows puede estar en OneDrive o en otra unidad)."""
    if id_ not in CONOCIDAS:
        return None
    _, _, guid, xdg, defecto = CONOCIDAS[id_]
    if ES_WINDOWS:
        try:
            import ctypes
            import uuid
            g = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(guid).bytes_le)
            p = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
                ruta = Path(p.value)
                ctypes.windll.ole32.CoTaskMemFree(p)
                return ruta
        except Exception:  # noqa: BLE001
            pass
    else:
        try:
            r = subprocess.run(["xdg-user-dir", xdg], capture_output=True, text=True, timeout=2).stdout.strip()
            if r and Path(r) != Path.home():
                return Path(r)
        except (OSError, subprocess.SubprocessError):
            pass
    return Path.home() / defecto


def _unidades() -> list[Path]:
    if ES_WINDOWS:
        import ctypes
        mascara = ctypes.windll.kernel32.GetLogicalDrives()
        return [Path(f"{chr(65 + i)}:\\") for i in range(26) if mascara >> i & 1 and Path(f"{chr(65 + i)}:\\").exists()]
    return [Path("/")]


def _oculto(entrada: os.DirEntry) -> bool:
    if entrada.name.startswith(".") or entrada.name.endswith(PARTE) or entrada.name.lower() in ("desktop.ini", "thumbs.db"):
        return True
    if ES_WINDOWS:
        try:
            return bool(entrada.stat(follow_symlinks=False).st_file_attributes & 0x6)   # HIDDEN | SYSTEM
        except OSError:
            return True
    return False


def nombre_seguro(nombre: str) -> str:
    """Un nombre de archivo que vale en Windows (sin rutas, sin caracteres prohibidos)."""
    nombre = str(nombre or "").replace("\\", "/").split("/")[-1]
    nombre = re.sub(r'[<>:"|?*\x00-\x1f]', "_", nombre).strip().rstrip(". ")
    base, punto, ext = nombre.rpartition(".")
    if (base if punto else nombre).lower() in NOMBRES_RESERVADOS:
        nombre = "_" + nombre
    if len(nombre) > 180:
        nombre = (base[:170] + "." + ext[:9]) if punto else nombre[:180]
    return nombre or "archivo"


def sin_pisar(carpeta: Path, nombre: str) -> Path:
    destino = carpeta / nombre
    if not destino.exists():
        return destino
    base, punto, ext = nombre.rpartition(".")
    if not punto or not base:
        base, ext = nombre, ""
    for i in range(2, 10000):
        c = carpeta / (f"{base} ({i})" + (f".{ext}" if ext else ""))
        if not c.exists():
            return c
    raise ArchivoError("Hay demasiados archivos con ese nombre.")


def a_papelera(ruta: Path):
    """Manda un archivo o carpeta a la Papelera (Windows) o a la papelera del escritorio (Linux)."""
    if ES_WINDOWS:
        import ctypes
        from ctypes import wintypes

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                        ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                        ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
        op = SHFILEOPSTRUCTW(None, 3, str(ruta) + "\0", None, 0x0040 | 0x0010 | 0x0004 | 0x0400)  # ALLOWUNDO, NOCONFIRMATION, SILENT, NOERRORUI
        r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if r != 0 or op.fAnyOperationsAborted:
            raise ArchivoError("Windows no pudo mandarlo a la Papelera (¿está abierto en algún programa?).")
        return
    papelera = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Trash"
    (papelera / "files").mkdir(parents=True, exist_ok=True)
    (papelera / "info").mkdir(parents=True, exist_ok=True)
    destino = sin_pisar(papelera / "files", ruta.name)
    from urllib.parse import quote
    (papelera / "info" / (destino.name + ".trashinfo")).write_text(
        f"[Trash Info]\nPath={quote(str(ruta))}\nDeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n", encoding="utf-8")
    shutil.move(str(ruta), str(destino))


# =============================================================================== servicio ====
class Archivos:
    def __init__(self, servidor):
        self.s = servidor
        self._lock = threading.Lock()
        self._enlaces: dict[str, dict] = {}     # llave → {ruta, hasta, nombre, de}
        self._subidas: dict[str, dict] = {}
        self._miniaturas: dict[tuple, bytes] = {}
        self.archivo_envios = CARPETA_DATOS / "envios.json"
        self.bandeja = CARPETA_DATOS / "bandeja"         # lo que se suelta en la ventana del PC para el móvil
        self.envios: list[dict] = self._cargar_envios()
        servidor.extras["archivos"] = self

    # ---------------------------------------------------------------- permisos ----
    @property
    def cfg(self) -> dict:
        return self.s.nucleo.cfg.get("archivos", {})

    def recibidos(self) -> Path:
        propia = str(self.cfg.get("carpeta_recibidos") or "").strip()
        return Path(propia) if propia else CARPETA_RECIBIDOS

    def raices(self) -> list[dict]:
        """Por dónde se puede navegar."""
        lista = [{"id": "recibidos", "nombre": "Recibidos", "icono": "inbox", "ruta": str(self.recibidos())}]
        for id_, (nombre, icono, *_r) in CONOCIDAS.items():
            c = carpeta_conocida(id_)
            if c and c.is_dir():
                lista.append({"id": id_, "nombre": nombre, "icono": icono, "ruta": str(c)})
        lista.append({"id": "inicio", "nombre": "Carpeta personal", "icono": "house", "ruta": str(Path.home())})
        if self.cfg.get("todo_el_pc"):
            for u in _unidades():
                letra = str(u)[:1]
                lista.append({"id": "unidad:" + str(u), "nombre": f"Disco {letra}:" if ES_WINDOWS else "Todo el sistema",
                              "icono": "hard-drive", "ruta": str(u)})
        return lista

    def _dentro(self, ruta: Path) -> bool:
        try:
            r = ruta.resolve()
        except OSError:
            return False
        for raiz in self.raices():
            try:
                b = Path(raiz["ruta"]).resolve()
            except OSError:
                continue
            if r == b or b in r.parents:
                return True
        return False

    def ruta_valida(self, ruta: str, debe_existir: bool = True) -> Path:
        if not isinstance(ruta, str) or not ruta or "\x00" in ruta or len(ruta) > 1000:
            raise ArchivoError("Ruta no válida.")
        p = Path(ruta)
        if not p.is_absolute():
            raise ArchivoError("Ruta no válida.")
        if not self._dentro(p):
            raise ArchivoError("Esa carpeta no se puede abrir desde fuera del PC.", 403)
        if debe_existir and not p.exists():
            raise ArchivoError("Ya no existe (¿se ha movido o borrado?).", 404)
        return p

    # ----------------------------------------------------------------- listar ----
    def listar(self, ruta: str) -> dict:
        p = self.ruta_valida(ruta)
        if not p.is_dir():
            raise ArchivoError("No es una carpeta.")
        if p == self.recibidos():
            p.mkdir(parents=True, exist_ok=True)
        items, truncado = [], False
        try:
            with os.scandir(p) as it:
                for e in it:
                    if _oculto(e):
                        continue
                    if len(items) >= MAX_LISTADO:
                        truncado = True
                        break
                    try:
                        st = e.stat()
                        carpeta = e.is_dir()
                    except OSError:
                        continue
                    ext = "" if carpeta else os.path.splitext(e.name)[1].lower()
                    items.append({"nombre": e.name, "ruta": os.path.join(str(p), e.name), "carpeta": carpeta,
                                  "tam": 0 if carpeta else st.st_size, "mod": round(st.st_mtime), "ext": ext,
                                  "imagen": ext in IMAGENES})
        except PermissionError:
            raise ArchivoError("Windows no deja abrir esta carpeta.", 403) from None
        items.sort(key=lambda x: (not x["carpeta"], x["nombre"].casefold()))
        # migas: desde la raíz que la contiene
        raiz = next((r for r in sorted(self.raices(), key=lambda r: -len(r["ruta"]))
                     if Path(r["ruta"]).resolve() == p.resolve() or Path(r["ruta"]).resolve() in p.resolve().parents), None)
        migas = []
        if raiz:
            base = Path(raiz["ruta"])
            migas.append({"nombre": raiz["nombre"], "ruta": str(base)})
            try:
                rel = p.resolve().relative_to(base.resolve())
                actual = base
                for parte in rel.parts:
                    actual = actual / parte
                    migas.append({"nombre": parte, "ruta": str(actual)})
            except ValueError:
                pass
        libre = None
        try:
            libre = shutil.disk_usage(p).free
        except OSError:
            pass
        return {"ruta": str(p), "items": items, "truncado": truncado, "migas": migas, "libre": libre,
                "padre": migas[-2]["ruta"] if len(migas) > 1 else None}

    # ---------------------------------------------------------------- operaciones ----
    def crear_carpeta(self, dentro: str, nombre: str) -> dict:
        p = self.ruta_valida(dentro)
        nombre = nombre_seguro(nombre)
        destino = p / nombre
        if destino.exists():
            raise ArchivoError("Ya hay algo con ese nombre.", 409)
        destino.mkdir()
        return {"ruta": str(destino), "nombre": nombre}

    def renombrar(self, ruta: str, nombre: str) -> dict:
        p = self.ruta_valida(ruta)
        if self._es_raiz(p):
            raise ArchivoError("Las carpetas principales no se pueden renombrar.")
        nombre = nombre_seguro(nombre)
        destino = p.with_name(nombre)
        if destino.exists() and destino.resolve() != p.resolve():
            raise ArchivoError("Ya hay algo con ese nombre.", 409)
        p.rename(destino)
        return {"ruta": str(destino), "nombre": nombre}

    def borrar(self, ruta: str):
        p = self.ruta_valida(ruta)
        if self._es_raiz(p):
            raise ArchivoError("Las carpetas principales no se pueden borrar.")
        a_papelera(p)

    def _es_raiz(self, p: Path) -> bool:
        r = p.resolve()
        return any(Path(x["ruta"]).resolve() == r for x in self.raices()) or r == Path.home().resolve()

    def abrir_en_pc(self, ruta: str):
        p = self.ruta_valida(ruta)
        if os.environ.get("PILOTOPC_SIMULAR_SISTEMA") == "1":
            return
        if ES_WINDOWS:
            os.startfile(str(p))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # ------------------------------------------------------------------ bajar ----
    def enlace(self, ruta: Path, de: dict, adjunto: bool = True) -> str:
        """Dirección de descarga que vale 10 minutos (la llave va dentro: el navegador la baja él solo)."""
        if not ruta.is_file():
            raise ArchivoError("Solo se pueden descargar archivos (no carpetas).")
        llave = secrets.token_urlsafe(24)
        ahora = time.time()
        with self._lock:
            for k in [k for k, v in self._enlaces.items() if v["hasta"] < ahora]:
                del self._enlaces[k]
            self._enlaces[llave] = {"ruta": str(ruta), "hasta": ahora + ENLACE_VALE, "de": de.get("tipo"),
                                    "adjunto": adjunto}
        return f"/api/archivos/bajar/{llave}/{_nombre_url(ruta.name)}"

    def usar_enlace(self, llave: str) -> dict | None:
        with self._lock:
            e = self._enlaces.get(llave)
        if not e or e["hasta"] < time.time():
            return None
        if e["de"] != "local" and not self.s.remoto_activo:
            return None
        return e

    def miniatura(self, ruta: str, lado: int = 192) -> bytes:
        p = self.ruta_valida(ruta)
        if p.suffix.lower() not in IMAGENES or not p.is_file():
            raise ArchivoError("No es una imagen.")
        st = p.stat()
        clave = (str(p), st.st_mtime, st.st_size, lado)
        with self._lock:
            if clave in self._miniaturas:
                return self._miniaturas[clave]
        if st.st_size > 80 * 1024 * 1024:
            raise ArchivoError("Imagen demasiado grande para la vista previa.")
        from PIL import Image, ImageOps
        with Image.open(p) as img:
            img.draft("RGB", (lado * 2, lado * 2))
            img = ImageOps.exif_transpose(img)
            img.thumbnail((lado, lado))
            datos = io.BytesIO()
            img.convert("RGB").save(datos, "JPEG", quality=78)
        jpg = datos.getvalue()
        with self._lock:
            if len(self._miniaturas) > 400:
                self._miniaturas.clear()
            self._miniaturas[clave] = jpg
        return jpg

    # ------------------------------------------------------------------ subir ----
    def empezar_subida(self, carpeta: str | None, nombre: str, tam: int, quien: dict, enviar_a: str | None = None) -> dict:
        """`enviar_a` (solo la ventana del PC): el archivo va a la bandeja y se envía a ese dispositivo al terminar."""
        if enviar_a is not None:
            if quien.get("tipo") != "local":
                raise ArchivoError("Solo desde la ventana del PC.", 403)
            self.bandeja.mkdir(parents=True, exist_ok=True)
            destino = self.bandeja
        else:
            destino = self.ruta_valida(carpeta, debe_existir=False) if carpeta else self.recibidos()
        destino.mkdir(parents=True, exist_ok=True)
        if not destino.is_dir():
            raise ArchivoError("La carpeta de destino no es válida.")
        if not isinstance(tam, int) or tam < 0 or tam > 64 * 1024 ** 3:
            raise ArchivoError("Tamaño no válido.")
        try:
            if shutil.disk_usage(destino).free < tam + 200 * 1024 * 1024:
                raise ArchivoError("No hay espacio suficiente en el disco del PC.", 507)
        except OSError:
            pass
        nombre = nombre_seguro(nombre)
        id_ = secrets.token_hex(8)
        parte = destino / f".{nombre}.{id_}{PARTE}"
        parte.write_bytes(b"")
        if ES_WINDOWS:
            try:
                import ctypes
                ctypes.windll.kernel32.SetFileAttributesW(str(parte), 0x2)     # oculto mientras se sube
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            self._limpiar_subidas()
            self._subidas[id_] = {"id": id_, "parte": parte, "carpeta": destino, "nombre": nombre, "tam": tam,
                                  "recibido": 0, "ts": time.time(), "de": quien.get("id"),
                                  "quien": quien.get("nombre", ""), "lock": threading.Lock(), "enviar_a": enviar_a,
                                  "quien_d": dict(quien)}
        return {"id": id_, "trozo": TROZO, "recibido": 0}

    def estado_subida(self, id_: str, quien: dict) -> dict:
        s = self._subida(id_, quien)
        return {"id": id_, "recibido": s["recibido"], "tam": s["tam"]}

    def _subida(self, id_: str, quien: dict) -> dict:
        with self._lock:
            s = self._subidas.get(id_)
        if not s or s["de"] != quien.get("id"):
            raise ArchivoError("Esa subida ya no existe: empieza de nuevo.", 404)
        return s

    def trozo(self, id_: str, desde: int, datos: bytes, quien: dict) -> dict:
        """Escribe un trozo. Bloquea (disco): llámalo en un hilo."""
        s = self._subida(id_, quien)
        with s["lock"]:
            if desde != s["recibido"]:
                raise ArchivoError("desfase", 409)
            if len(datos) > MAX_TROZO or s["recibido"] + len(datos) > s["tam"]:
                raise ArchivoError("Trozo no válido.")
            with open(s["parte"], "r+b") as f:
                f.seek(desde)
                f.write(datos)
            s["recibido"] += len(datos)
            s["ts"] = time.time()
            if s["recibido"] < s["tam"]:
                return {"recibido": s["recibido"], "completo": False}
            final = sin_pisar(s["carpeta"], s["nombre"])
            if ES_WINDOWS:
                try:
                    import ctypes
                    ctypes.windll.kernel32.SetFileAttributesW(str(s["parte"]), 0x80)   # normal
                except Exception:  # noqa: BLE001
                    pass
            os.replace(s["parte"], final)
        with self._lock:
            self._subidas.pop(id_, None)
        if s["enviar_a"] is not None:
            envio = self.enviar(final, s["enviar_a"], s["quien_d"])
            return {"recibido": s["recibido"], "completo": True, "nombre": final.name, "envio": envio}
        self.s.nucleo.log(f"📥 Recibido «{final.name}» ({_tam(s['tam'])})" + (f" desde «{s['quien']}»" if s["quien"] else "")
                          + f" → {final.parent}")
        self.s.emitir({"t": "archivos", "carpeta": str(final.parent)})
        return {"recibido": s["recibido"], "completo": True, "ruta": str(final), "nombre": final.name}

    def cancelar_subida(self, id_: str, quien: dict):
        s = self._subida(id_, quien)
        with self._lock:
            self._subidas.pop(id_, None)
        try:
            s["parte"].unlink()
        except OSError:
            pass

    def _limpiar_subidas(self):
        """Subidas abandonadas hace más de un día: fuera."""
        for k, s in list(self._subidas.items()):
            if time.time() - s["ts"] > 86400:
                self._subidas.pop(k, None)
                try:
                    s["parte"].unlink()
                except OSError:
                    pass

    # -------------------------------------------------------------- enviar al móvil ----
    def _cargar_envios(self) -> list[dict]:
        try:
            lista = json.loads(self.archivo_envios.read_text(encoding="utf-8")).get("envios", [])
            return [e for e in lista if isinstance(e, dict) and time.time() - e.get("ts", 0) < 7 * 86400]
        except (OSError, ValueError):
            return []

    def _guardar_envios(self):
        try:
            self.archivo_envios.parent.mkdir(parents=True, exist_ok=True)
            self.archivo_envios.write_text(json.dumps({"envios": self.envios}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def enviar(self, ruta: Path, para: str, de: dict) -> dict:
        if not ruta.is_file():
            raise ArchivoError("Solo se pueden enviar archivos.")
        destinatario = "todos"
        if para and para != "todos":
            d = self.s.dispositivos.buscar(para)
            if not d:
                raise ArchivoError("Ese dispositivo ya no está vinculado.")
            destinatario = d["id"]
        e = {"id": secrets.token_hex(6), "ts": round(time.time()), "ruta": str(ruta), "nombre": ruta.name,
             "tam": ruta.stat().st_size, "para": destinatario, "de": de.get("nombre", "PC")}
        with self._lock:
            self.envios = [x for x in self.envios if time.time() - x["ts"] < 7 * 86400][-49:] + [e]
            self._guardar_envios()
        filtro = None if destinatario == "todos" else (lambda q, d=destinatario: q.get("id") == d)
        self.s.emitir({"t": "envio", "envio": self.publico(e)}, filtro=filtro)
        avisos = self.s.extras.get("avisos")
        if avisos:
            avisos.nuevo("archivo", f"Archivo de tu PC: {e['nombre']}", f"{_tam(e['tam'])} · toca para descargarlo",
                         envio=e["id"], silencioso=True)
        self.s.nucleo.log(f"📤 «{e['nombre']}» preparado para " + ("tus dispositivos" if destinatario == "todos"
                                                                   else f"«{self.s.dispositivos.buscar(destinatario)['nombre']}»"))
        return self.publico(e)

    @staticmethod
    def publico(e: dict) -> dict:
        return {k: e[k] for k in ("id", "ts", "nombre", "tam", "para", "de")}

    def envios_de(self, quien: dict) -> list[dict]:
        with self._lock:
            lista = [e for e in self.envios if quien.get("tipo") == "local" or e["para"] in ("todos", quien.get("id"))]
        return [self.publico(e) for e in reversed(lista)]

    def envio(self, id_: str, quien: dict) -> dict | None:
        with self._lock:
            e = next((x for x in self.envios if x["id"] == id_), None)
        if not e or (quien.get("tipo") != "local" and e["para"] not in ("todos", quien.get("id"))):
            return None
        return e

    def quitar_envio(self, id_: str, quien: dict) -> bool:
        e = self.envio(id_, quien)
        if not e:
            return False
        with self._lock:
            self.envios = [x for x in self.envios if x["id"] != id_]
            self._guardar_envios()
        try:
            p = Path(e["ruta"])
            if self.bandeja.resolve() in p.resolve().parents:
                p.unlink()
        except OSError:
            pass
        self.s.emitir({"t": "envio_quitado", "id": id_})
        return True

    def a_bandeja(self, nombre: str) -> Path:
        """Para «Enviar al móvil» un archivo soltado en la ventana del PC: se sube primero aquí."""
        self.bandeja.mkdir(parents=True, exist_ok=True)
        return sin_pisar(self.bandeja, nombre_seguro(nombre))


def _nombre_url(nombre: str) -> str:
    from urllib.parse import quote
    return quote(nombre[:150], safe="")


def _tam(n: int) -> str:
    for unidad in ("B", "KB", "MB", "GB"):
        if n < 1024 or unidad == "GB":
            return f"{n:.0f} {unidad}" if unidad == "B" else f"{n:.1f} {unidad}".replace(".", ",")
        n /= 1024
    return f"{n} B"
