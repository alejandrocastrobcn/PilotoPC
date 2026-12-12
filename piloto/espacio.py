"""Espacio en disco: que PilotoPC no dependa de un disco C: lleno y lo diga claro cuando pase.

- Las descargas e instalaciones (actualizaciones, librerías) usan una carpeta temporal en el disco de PilotoPC
  (`.temporal`), no la de Windows, que está en C:.
- `MOVER_A_OTRO_DISCO.bat` lleva PilotoPC, los modelos de IA y su navegador a otro disco y apunta las carpetas
  nuevas en las variables de tu usuario: `variables_de_usuario()` las lee aunque PilotoPC se abriera antes.

Solo librería estándar: se usa antes de comprobar que están instaladas las demás.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

from .config import RAIZ

TEMPORAL = RAIZ / ".temporal"
VARIABLES_DE_USUARIO = ("OLLAMA_MODELS", "PLAYWRIGHT_BROWSERS_PATH")
MOVER = "MOVER_A_OTRO_DISCO.bat"
_SEÑALES_LLENO = ("errno 28", "no space left", "not enough space", "winerror 112", "espacio suficiente",
                  "disk full", "disco está lleno", "disco esta lleno")


def variables_de_usuario() -> None:
    """Windows: las carpetas de los modelos de IA y del navegador que tu usuario tiene apuntadas (p. ej. en D:).
    Un programa abierto antes de cambiarlas no las ve; aquí se leen del registro, que es lo que vale."""
    if not sys.platform.startswith("win"):
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            for nombre in VARIABLES_DE_USUARIO:
                try:
                    valor, tipo = winreg.QueryValueEx(k, nombre)
                except OSError:
                    continue
                if isinstance(valor, str) and valor.strip():
                    os.environ[nombre] = os.path.expandvars(valor) if tipo == winreg.REG_EXPAND_SZ else valor
    except OSError:
        pass


def carpeta_temporal() -> Path:
    """Carpeta temporal en el disco de PilotoPC (si no se puede crear, la de Windows)."""
    try:
        TEMPORAL.mkdir(exist_ok=True)
        return TEMPORAL
    except OSError:
        return Path(tempfile.gettempdir())


def entorno_pip() -> dict:
    """Entorno para `pip install`: sus temporales en el disco de PilotoPC (el de Windows puede estar lleno)."""
    env = dict(os.environ)
    t = str(carpeta_temporal())
    env["TMP"] = env["TEMP"] = env["TMPDIR"] = t
    return env


def limpiar_temporal() -> None:
    shutil.rmtree(TEMPORAL, ignore_errors=True)


def disco_lleno(texto: str | BaseException | None) -> bool:
    """¿Este error (o salida de pip) es porque no queda sitio en el disco?"""
    if isinstance(texto, OSError) and getattr(texto, "errno", None) == 28:
        return True
    if isinstance(texto, OSError) and getattr(texto, "winerror", None) == 112:
        return True
    t = str(texto or "").lower()
    return any(s in t for s in _SEÑALES_LLENO)


def libre(ruta: str | Path) -> int | None:
    try:
        return shutil.disk_usage(str(ruta)).free
    except OSError:
        return None


def unidad(ruta: str | Path) -> str:
    """«C:» en Windows; en otros sistemas la ruta tal cual."""
    s = str(ruta)
    if len(s) >= 2 and s[1] == ":" and s[0].isalpha():
        return s[:2].upper()
    return os.path.splitdrive(s)[0] or s   # \\servidor\carpeta, o la ruta tal cual fuera de Windows


def discos_importantes() -> list[tuple[str, Path]]:
    """Los discos de los que depende PilotoPC: el suyo, el de Windows (temporales, Descargas) y el de los modelos."""
    rutas = [RAIZ, Path(tempfile.gettempdir()), Path.home()]
    modelos = os.environ.get("OLLAMA_MODELS") or str(Path.home() / ".ollama" / "models")
    rutas.append(Path(modelos))
    vistos: dict[str, Path] = {}
    for r in rutas:
        while not r.exists() and r.parent != r:   # la carpeta puede no existir aún: vale su disco
            r = r.parent
        vistos.setdefault(unidad(r), r)
    return list(vistos.items())


def poco_espacio(minimo: int = 500 * 1024 ** 2) -> list[tuple[str, int]]:
    """[(«C:», bytes libres)] de los discos de PilotoPC que tienen menos de `minimo` libre."""
    faltan = []
    for nombre, ruta in discos_importantes():
        b = libre(ruta)
        if b is not None and b < minimo:
            faltan.append((nombre, b))
    return faltan


def tam(b: float) -> str:
    if b >= 1024 ** 3:
        return f"{b / 1024 ** 3:.1f} GB".replace(".", ",")
    return f"{b / 1024 ** 2:.0f} MB"


def consejo_lleno(discos: list[tuple[str, int]] | None = None) -> str:
    """Qué decirle a la persona cuando no hay sitio."""
    discos = discos if discos is not None else poco_espacio()
    if discos:
        que = " y ".join(f"{d} (quedan {tam(b)})" for d, b in discos)
        texto = f"No queda espacio en el disco {que}."
    else:
        texto = "No queda espacio en el disco."
    return (texto + " Libera espacio, o mueve PilotoPC y la IA a otro disco con un doble clic en "
            f"{MOVER} (en la carpeta de PilotoPC).")
