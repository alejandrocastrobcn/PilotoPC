"""Portapapeles compartido entre el PC y el móvil (texto e imágenes).

- Lo que copias en el PC aparece en el móvil (evento «portapapeles»), si «Compartir el portapapeles» está
  encendido. Solo a los móviles vinculados: nunca a navegadores de otros ordenadores (pueden ser compartidos).
- Desde el móvil puedes poner texto o una imagen en el portapapeles del PC, y pegarla (Ctrl+V) donde esté
  el cursor.
- Historial corto en memoria (no se guarda en disco: puede haber contraseñas).

Windows: texto con pyperclip, imágenes con PIL.ImageGrab y CF_DIB; los cambios se detectan con
GetClipboardSequenceNumber (no cuesta nada). Otros sistemas: pyperclip/xclip (para las pruebas).
"""
from __future__ import annotations

import hashlib
import io
import secrets
import subprocess
import sys
import threading
import time
from collections import deque

ES_WINDOWS = sys.platform.startswith("win")
MAX_TEXTO = 200_000                  # caracteres que se mandan al móvil
MAX_IMAGEN = 12 * 1024 * 1024        # bytes de PNG
HISTORIAL = 15


# ======================================================================= acceso al sistema ====
def _secuencia() -> int | None:
    if not ES_WINDOWS:
        return None
    import ctypes
    return int(ctypes.windll.user32.GetClipboardSequenceNumber())


def leer_texto() -> str:
    import pyperclip
    try:
        return pyperclip.paste() or ""
    except Exception:  # noqa: BLE001  (sin portapapeles: sin xclip, sesión bloqueada…)
        return ""


def escribir_texto(texto: str):
    import pyperclip
    pyperclip.copy(texto)


def leer_otros():
    """Lo que no es texto: ("imagen", PIL.Image) o ("archivos", [rutas]) (copiados en el Explorador); o None."""
    try:
        from PIL import Image, ImageGrab
        if not ES_WINDOWS and sys.platform != "darwin":
            # en Linux PIL llama a xclip: solo si de verdad hay algo de eso (si no, ensucia la consola)
            tipos = subprocess.run(["xclip", "-selection", "clipboard", "-t", "TARGETS", "-o"], capture_output=True,
                                   timeout=3, text=True).stdout.split()
            if "text/uri-list" in tipos:
                from urllib.parse import unquote, urlsplit
                crudo = subprocess.run(["xclip", "-selection", "clipboard", "-t", "text/uri-list", "-o"],
                                       capture_output=True, timeout=3, text=True).stdout
                rutas = [unquote(urlsplit(x.strip()).path) for x in crudo.splitlines() if x.startswith("file://")]
                return ("archivos", rutas) if rutas else None
            if "image/png" not in tipos:
                return None
        r = ImageGrab.grabclipboard()
        if isinstance(r, Image.Image):
            return ("imagen", r)
        if isinstance(r, list) and r:
            return ("archivos", [str(x) for x in r])
    except Exception:  # noqa: BLE001
        pass
    return None


def leer_imagen():
    o = leer_otros()
    return o[1] if o and o[0] == "imagen" else None


def _archivos(rutas: list[str]) -> list[dict]:
    import os
    res = []
    for r in rutas[:50]:
        try:
            st = os.stat(r)
        except OSError:
            continue
        carpeta = os.path.isdir(r)
        res.append({"nombre": os.path.basename(r.rstrip("\\/")) or r, "ruta": r, "carpeta": carpeta,
                    "tam": 0 if carpeta else st.st_size})
    return res


def escribir_imagen(png: bytes):
    from PIL import Image
    img = Image.open(io.BytesIO(png))
    img.load()
    if ES_WINDOWS:
        _escribir_dib(img)
        return
    datos = io.BytesIO()
    img.save(datos, "PNG")
    # xclip se queda vivo sirviendo la imagen hasta que otro copie algo: no hay que esperarlo
    p = subprocess.Popen(["xclip", "-selection", "clipboard", "-t", "image/png", "-i"], stdin=subprocess.PIPE,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p.stdin.write(datos.getvalue())
    p.stdin.close()
    time.sleep(0.15)


def _escribir_dib(img):
    """Imagen al portapapeles de Windows (CF_DIB = un BMP sin su cabecera de archivo)."""
    import ctypes
    from ctypes import wintypes
    datos = io.BytesIO()
    img.convert("RGB").save(datos, "BMP")
    dib = datos.getvalue()[14:]
    k32, u32 = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32", use_last_error=True)
    k32.GlobalAlloc.restype = wintypes.HGLOBAL
    k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k32.GlobalLock.restype = wintypes.LPVOID
    k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    u32.SetClipboardData.restype = wintypes.HANDLE
    u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    u32.OpenClipboard.argtypes = [wintypes.HWND]
    for _ in range(10):                       # otro programa puede tenerlo abierto un instante
        if u32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("El portapapeles del PC está ocupado por otro programa.")
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0002, len(dib))          # GMEM_MOVEABLE
        p = k32.GlobalLock(h)
        ctypes.memmove(p, dib, len(dib))
        k32.GlobalUnlock(h)
        if not u32.SetClipboardData(8, h):             # CF_DIB
            k32.GlobalFree(h)
            raise RuntimeError("Windows no aceptó la imagen.")
    finally:
        u32.CloseClipboard()


def a_png(img) -> tuple[bytes, int, int]:
    datos = io.BytesIO()
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA")
    img.save(datos, "PNG", optimize=False, compress_level=3)
    return datos.getvalue(), img.width, img.height


# ============================================================================== servicio ====
class Portapapeles:
    def __init__(self, servidor):
        self.s = servidor
        self._lock = threading.Lock()
        self.historial: deque[dict] = deque(maxlen=HISTORIAL)
        self._imagenes: dict[str, bytes] = {}           # id → PNG (solo las del historial)
        self._huella = ""                                # lo último visto (para notar cambios)
        self._propio = ""                                # lo último que escribimos nosotros (no avisar de eso)
        self._sec: int | None = None
        self._parar = threading.Event()
        self._hilo: threading.Thread | None = None
        self.error: str | None = None
        servidor.extras["portapapeles"] = self

    @property
    def compartir(self) -> bool:
        return bool(self.s.nucleo.cfg.get("portapapeles", {}).get("compartir", True))

    # ------------------------------------------------------------------- leer ----
    def actual(self) -> dict:
        """Lo que hay ahora en el portapapeles del PC."""
        return self._leer() or {"tipo": "vacio"}

    def _leer(self) -> dict | None:
        """Lee el portapapeles y lo apunta en el historial. None si está vacío (o es demasiado grande)."""
        otro = leer_otros()
        if otro and otro[0] == "imagen":
            png, ancho, alto = a_png(otro[1])
            if len(png) > MAX_IMAGEN:
                return {"tipo": "imagen", "grande": True, "ancho": ancho, "alto": alto}
            return self._anotar({"tipo": "imagen", "ancho": ancho, "alto": alto, "origen": "pc"}, png,
                                hashlib.sha1(png).hexdigest())
        if otro and otro[0] == "archivos":
            lista = _archivos(otro[1])
            if lista:
                return self._anotar({"tipo": "archivos", "archivos": lista, "origen": "pc"}, None,
                                    hashlib.sha1("\n".join(x["ruta"] for x in lista).encode("utf-8", "replace")).hexdigest())
        texto = leer_texto()
        if not texto:
            return None
        return self._anotar({"tipo": "texto", "texto": texto[:MAX_TEXTO], "recortado": len(texto) > MAX_TEXTO,
                             "origen": "pc"}, None, hashlib.sha1(texto.encode("utf-8", "replace")).hexdigest())

    def huella_actual(self) -> str:
        """Huella barata de lo que hay (para notar cambios sin apuntar nada)."""
        otro = leer_otros()
        if otro and otro[0] == "imagen":
            return "i" + hashlib.sha1(otro[1].tobytes()).hexdigest()
        if otro and otro[0] == "archivos":
            return "a" + hashlib.sha1("\n".join(otro[1]).encode("utf-8", "replace")).hexdigest()
        return "t" + hashlib.sha1(leer_texto().encode("utf-8", "replace")).hexdigest()

    def archivo_de(self, id_: str, n: int) -> dict | None:
        """Un archivo copiado en el PC (para descargarlo desde el móvil)."""
        with self._lock:
            e = next((x for x in self.historial if x["id"] == id_ and x["tipo"] == "archivos"), None)
        if not e or not 0 <= n < len(e["archivos"]):
            return None
        return e["archivos"][n]

    def imagen(self, id_: str) -> bytes | None:
        with self._lock:
            return self._imagenes.get(id_)

    def lista(self) -> list[dict]:
        with self._lock:
            return list(self.historial)[::-1]

    def _anotar(self, entrada: dict, png: bytes | None, huella: str) -> dict:
        """Añade al historial (si no es lo mismo que lo último). Devuelve la entrada."""
        with self._lock:
            ultima = self.historial[-1] if self.historial else None
            if ultima and ultima.get("_h") == huella:
                return {k: v for k, v in ultima.items() if k != "_h"}
            e = {"id": secrets.token_hex(5), "ts": round(time.time(), 1), **entrada, "_h": huella}
            self.historial.append(e)
            if png is not None:
                self._imagenes[e["id"]] = png
            vivos = {x["id"] for x in self.historial}
            for k in [k for k in self._imagenes if k not in vivos]:
                del self._imagenes[k]
            return {k: v for k, v in e.items() if k != "_h"}

    # ----------------------------------------------------------------- escribir ----
    def poner_texto(self, texto: str, origen: str) -> dict:
        texto = str(texto)[:MAX_TEXTO]
        h = hashlib.sha1(texto.encode("utf-8", "replace")).hexdigest()
        escribir_texto(texto)
        self._sec = _secuencia()
        self._propio = self._huella = "t" + h
        return self._anotar({"tipo": "texto", "texto": texto, "origen": origen}, None, h)

    def poner_imagen(self, png: bytes, origen: str) -> dict:
        if len(png) > MAX_IMAGEN:
            raise ValueError("La imagen es demasiado grande (máximo 12 MB).")
        from PIL import Image
        img = Image.open(io.BytesIO(png))
        ancho, alto = img.size
        h = hashlib.sha1(png).hexdigest()
        escribir_imagen(png)
        self._sec = _secuencia()
        self._propio = self._huella = self.huella_actual()   # lo que se lea luego será esto (no avisar)
        return self._anotar({"tipo": "imagen", "ancho": ancho, "alto": alto, "origen": origen}, png, h)

    # ------------------------------------------------------------- vigilar el PC ----
    def iniciar(self):
        if self._hilo and self._hilo.is_alive():
            return
        self._parar.clear()
        self._hilo = threading.Thread(target=self._vigilar, name="portapapeles", daemon=True)
        self._hilo.start()

    def detener(self):
        self._parar.set()

    def _hay_moviles_conectados(self) -> bool:
        return any(c.quien.get("tipo") == "movil" for c in list(self.s.clientes))

    def _vigilar(self):
        """Cuando se copia algo en el PC, se avisa a los móviles conectados."""
        primera = True
        while not self._parar.wait(0.6 if ES_WINDOWS else 1.5):
            if not self.compartir or not self._hay_moviles_conectados():
                primera = True               # al volver, no avisar de lo que ya había copiado
                continue
            try:
                sec = _secuencia()
                if sec is not None and sec == self._sec and not primera:
                    continue
                self._sec = sec
                h = self.huella_actual()
                if h == self._huella:
                    primera = False
                    continue
                self._huella = h
                if primera or h == self._propio:
                    primera = False
                    continue
                e = self._leer()
                self.error = None
                if e and not e.get("grande") and (e["tipo"] != "texto" or e["texto"].strip()):
                    self.s.emitir({"t": "portapapeles", "entrada": e}, filtro=lambda q: q.get("tipo") == "movil")
            except Exception as ex:  # noqa: BLE001
                if self.error != str(ex):
                    self.error = str(ex)
                    self.s.nucleo.log(f"⚠ No puedo leer el portapapeles del PC: {ex}", "aviso")
