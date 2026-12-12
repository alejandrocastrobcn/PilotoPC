"""Antes de abrir: que estén instaladas las librerías que pide esta versión de PilotoPC.

Las actualizaciones instalan las librerías nuevas solas, pero si aquella vez falló (sin internet, antivirus,
PC apagado a mitad…), PilotoPC lo vuelve a intentar al abrirse, con una ventanita de progreso, en vez de
no arrancar sin explicar nada.

  python -m piloto.reparar --marcar     (INSTALAR.bat: «las librerías de esta versión ya están instaladas»)
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import threading
import time

from .config import CARPETA_DATOS, RAIZ

REQUISITOS = RAIZ / "requirements.txt"
MARCA = CARPETA_DATOS / "requisitos.json"
IMPRESCINDIBLES = ("aiohttp", "requests", "PIL", "qrcode", "psutil")   # sin estas no se puede abrir
REINTENTAR_CADA = 3600                     # si falló, no reintentar en cada arranque (sin internet tarda)
ultimo_error = ""                          # lo que dijo pip la última vez que falló (p. ej. disco lleno)


def _huella() -> str:
    try:
        return hashlib.sha256(REQUISITOS.read_bytes()).hexdigest()
    except OSError:
        return ""


def _leer() -> dict:
    try:
        d = json.loads(MARCA.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _escribir(d: dict):
    try:
        MARCA.parent.mkdir(parents=True, exist_ok=True)
        MARCA.write_text(json.dumps(d), encoding="utf-8")
    except OSError:
        pass


def marcar():
    """Las librerías de esta versión ya están instaladas."""
    _escribir({"huella": _huella(), "cuando": time.time()})


def faltan() -> list[str]:
    importlib.invalidate_caches()
    return [m for m in IMPRESCINDIBLES if importlib.util.find_spec(m) is None]


def _python_consola() -> str:
    from pathlib import Path
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        return str(exe.parent / "python.exe")
    return str(exe)


def instalar() -> tuple[bool, str]:
    from .espacio import entorno_pip, limpiar_temporal
    flags = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0
    try:   # temporales en el disco de PilotoPC y sin caché: el C: puede estar lleno
        r = subprocess.run([_python_consola(), "-m", "pip", "install", "-r", str(REQUISITOS),
                            "--disable-pip-version-check", "-q", "--no-cache-dir"], capture_output=True, text=True,
                           creationflags=flags, timeout=1800, cwd=str(RAIZ), env=entorno_pip())
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    finally:
        limpiar_temporal()
    return r.returncode == 0, (r.stderr or r.stdout or "")[-800:]


def _con_ventanita(trabajo):
    """Ejecuta `trabajo()` mostrando una ventana pequeña de «preparando…». Devuelve lo que devuelva."""
    resultado: list = []
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception:  # noqa: BLE001
        return trabajo()
    try:
        raiz = tk.Tk()
    except Exception:  # noqa: BLE001 — sin pantalla
        return trabajo()
    raiz.title("PilotoPC")
    raiz.configure(bg="#0b0d12")
    raiz.resizable(False, False)
    raiz.attributes("-topmost", True)
    ancho, alto = 420, 150
    raiz.geometry(f"{ancho}x{alto}+{(raiz.winfo_screenwidth() - ancho) // 2}+{(raiz.winfo_screenheight() - alto) // 2}")
    tk.Label(raiz, text="PilotoPC se está preparando", bg="#0b0d12", fg="#e6e8ee",
             font=("Segoe UI Semibold", 13)).pack(pady=(22, 4))
    tk.Label(raiz, text="Instalando las piezas de la versión nueva. Puede tardar un par de minutos.",
             bg="#0b0d12", fg="#8b90a0", font=("Segoe UI", 9), wraplength=380).pack()
    estilo = ttk.Style(raiz)
    try:
        estilo.theme_use("clam")
    except tk.TclError:
        pass
    estilo.configure("P.Horizontal.TProgressbar", troughcolor="#161a22", background="#22d3ee", bordercolor="#161a22",
                     lightcolor="#22d3ee", darkcolor="#22d3ee")
    barra = ttk.Progressbar(raiz, mode="indeterminate", length=360, style="P.Horizontal.TProgressbar")
    barra.pack(pady=18)
    barra.start(12)
    raiz.protocol("WM_DELETE_WINDOW", lambda: None)

    def hilo():
        resultado.append(trabajo())
        raiz.after(0, raiz.destroy)

    threading.Thread(target=hilo, daemon=True).start()
    raiz.mainloop()
    return resultado[0] if resultado else (False, "cancelado")


def revisar(con_ventana: bool = True) -> bool:
    """True si PilotoPC puede arrancar. Instala lo que falte cuando cambió requirements.txt."""
    huella = _huella()
    marca = _leer()
    falta = faltan()
    if not falta and marca.get("huella") == huella:
        return True
    if not falta and marca.get("fallo") == huella and time.time() - float(marca.get("cuando", 0)) < REINTENTAR_CADA:
        return True                        # falló hace poco: arrancar con lo que hay (hay planes B)
    global ultimo_error
    ok, texto = _con_ventanita(instalar) if con_ventana else instalar()
    ultimo_error = "" if ok else texto
    if ok:
        marcar()
    else:
        _escribir({**marca, "fallo": huella, "cuando": time.time(), "error": texto})
        try:
            from .config import CARPETA_REGISTROS
            CARPETA_REGISTROS.mkdir(parents=True, exist_ok=True)
            with (CARPETA_REGISTROS / "errores.log").open("a", encoding="utf-8") as f:
                f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] pip install falló:\n{texto}\n")
        except OSError:
            pass
    return not faltan()


if __name__ == "__main__" and "--marcar" in sys.argv:
    marcar()
