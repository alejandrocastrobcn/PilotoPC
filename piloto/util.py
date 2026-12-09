"""Utilidades comunes: extracción de JSON, imágenes, registro."""
from __future__ import annotations

import base64
import io
import json
import re
import sys
import threading
import time
from collections import deque
from datetime import datetime

ES_WINDOWS = sys.platform.startswith("win")


# ---------------------------------------------------------------- JSON ----
def extraer_json(texto: str) -> dict:
    """Saca el primer objeto JSON de la respuesta de un modelo, aunque venga
    envuelto en ```json ...```, con texto alrededor o con bloques <think>."""
    if texto is None:
        raise ValueError("respuesta vacía")
    t = re.sub(r"<think>.*?</think>", "", texto, flags=re.S | re.I).strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t.strip(), flags=re.I)
    try:
        v = json.loads(t)
        if isinstance(v, dict):
            return v
        if isinstance(v, list) and v and isinstance(v[0], dict):
            return v[0]
    except json.JSONDecodeError:
        pass
    # Buscar el primer {...} equilibrado respetando cadenas
    inicio = t.find("{")
    while inicio != -1:
        nivel, en_cadena, escape = 0, False, False
        for i in range(inicio, len(t)):
            c = t[i]
            if en_cadena:
                if escape:
                    escape = False
                elif c == "\\":
                    escape = True
                elif c == '"':
                    en_cadena = False
                continue
            if c == '"':
                en_cadena = True
            elif c == "{":
                nivel += 1
            elif c == "}":
                nivel -= 1
                if nivel == 0:
                    fragmento = t[inicio:i + 1]
                    try:
                        v = json.loads(fragmento)
                        if isinstance(v, dict):
                            return v
                    except json.JSONDecodeError:
                        # comas finales u otros errores típicos
                        limpio = re.sub(r",\s*([}\]])", r"\1", fragmento)
                        try:
                            return json.loads(limpio)
                        except json.JSONDecodeError:
                            pass
                    break
        inicio = t.find("{", inicio + 1)
    raise ValueError(f"no se encontró JSON válido en: {texto[:200]!r}")


def a_entero(v, defecto=None):
    try:
        if v is None or v == "":
            return defecto
        return int(round(float(v)))
    except (TypeError, ValueError):
        return defecto


def a_float(v, defecto=None):
    try:
        if v is None or v == "":
            return defecto
        return float(v)
    except (TypeError, ValueError):
        return defecto


# ------------------------------------------------------------- Imágenes ----
def imagen_a_b64(img, calidad: int = 80) -> str:
    """PIL.Image -> JPEG en base64 (sin prefijo data:)."""
    buf = io.BytesIO()
    if img.mode != "RGB":
        img = img.convert("RGB")
    img.save(buf, format="JPEG", quality=calidad)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def imagen_a_jpeg(img, calidad: int = 70) -> bytes:
    buf = io.BytesIO()
    if img.mode != "RGB":
        img = img.convert("RGB")
    img.save(buf, format="JPEG", quality=calidad)
    return buf.getvalue()


# -------------------------------------------------------------- Registro ----
class Registro:
    """Registro en memoria con ids incrementales (lo leen la GUI y el panel
    del móvil) y copia en archivo."""

    def __init__(self, archivo=None, maximo: int = 3000):
        self._lineas: deque = deque(maxlen=maximo)
        self._siguiente = 1
        self._lock = threading.Lock()
        self._archivo = archivo
        self._oyentes = []

    def __call__(self, mensaje: str, nivel: str = "info"):
        self.escribir(mensaje, nivel)

    def escribir(self, mensaje: str, nivel: str = "info"):
        hora = datetime.now().strftime("%H:%M:%S")
        with self._lock:
            entrada = {"id": self._siguiente, "hora": hora, "nivel": nivel, "texto": str(mensaje)}
            self._siguiente += 1
            self._lineas.append(entrada)
            oyentes = list(self._oyentes)
        if self._archivo:
            try:
                with open(self._archivo, "a", encoding="utf-8") as f:
                    f.write(f"{hora} [{nivel}] {mensaje}\n")
            except OSError:
                pass
        for o in oyentes:
            try:
                o(entrada)
            except Exception:
                pass
        if not oyentes:
            try:
                print(f"{hora} {mensaje}", flush=True)
            except UnicodeEncodeError:
                print(f"{hora} {mensaje}".encode("ascii", "replace").decode(), flush=True)

    def desde(self, id_desde: int = 0):
        with self._lock:
            return [e for e in self._lineas if e["id"] > id_desde]

    def suscribir(self, funcion):
        with self._lock:
            self._oyentes.append(funcion)


def ahora_archivo() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def cronometro():
    t0 = time.time()
    return lambda: time.time() - t0


def abrir_mss():
    """Crea el capturador de pantalla (compatible con mss 9 y 10+)."""
    import mss
    clase = getattr(mss, "MSS", None)
    return clase() if clase else mss.mss()


def buscar_programa(nombre: str, rutas_extra=()) -> str | None:
    """Busca un ejecutable en el PATH y en las rutas típicas de instalación
    (útil justo después de instalar algo, cuando el PATH aún no se ha refrescado)."""
    import os
    import shutil
    encontrado = shutil.which(nombre)
    if encontrado:
        return encontrado
    for r in rutas_extra:
        r = os.path.expandvars(r)
        if os.path.isfile(r):
            return r
    return None


RUTAS_NODE = (r"%ProgramFiles%\nodejs\node.exe", r"%LOCALAPPDATA%\Programs\nodejs\node.exe")
RUTAS_NPM = (r"%ProgramFiles%\nodejs\npm.cmd", r"%LOCALAPPDATA%\Programs\nodejs\npm.cmd")
RUTAS_OLLAMA = (r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe", r"%ProgramFiles%\Ollama\ollama.exe")
