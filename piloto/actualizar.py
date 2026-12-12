"""Actualizaciones automáticas desde GitHub.

PilotoPC mira si en tu repositorio de GitHub hay una versión más nueva
(comparando VERSION de piloto/__init__.py). Si la hay, descarga el código,
lo copia encima SIN tocar tus datos (config.json, tareas.json, resultados,
registros, perfil del navegador, .venv, node_modules), instala las
dependencias nuevas si cambiaron y vuelve a abrir la app.

Uso manual: python pilotopc.py --actualizar
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import requests

from . import VERSION
from .config import PREDETERMINADA, RAIZ
from .espacio import carpeta_temporal, consejo_lleno, disco_lleno, entorno_pip, libre, limpiar_temporal, unidad

URL_VERSION = "https://raw.githubusercontent.com/{repo}/{rama}/piloto/__init__.py"
URL_ZIP = "https://codeload.github.com/{repo}/zip/refs/heads/{rama}"
COPIAS = RAIZ / ".copia_seguridad"
MARCA = RAIZ / ".actualizado.json"

# Nunca se sobrescriben ni se borran
PRESERVAR = ("config.json", "tareas.json", "resultados", "registros", "perfil_navegador", "datos", "motor", ".venv",
             ".copia_seguridad",
             ".actualizado.json", ".sesion.json", ".git", "minecraft_bot/node_modules", "minecraft_bot/cache_auth",
             "minecraft_bot/package-lock.json")
# Carpetas de código donde se eliminan los archivos que ya no existen en la versión nueva
SINCRONIZAR = ("piloto/", "instalador/")


class ErrorActualizacion(Exception):
    pass


def _tupla(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "0")[:3]) or (0,)


def _preservado(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    return any(rel == p or rel.startswith(p + "/") for p in PRESERVAR) or "/__pycache__/" in f"/{rel}"


def _urls(cfg_act: dict) -> tuple[str, str]:
    # Vacío = el repositorio oficial (las instalaciones antiguas guardaron "repo": "")
    repo = str(cfg_act.get("repo") or PREDETERMINADA["actualizaciones"]["repo"]).strip().strip("/")
    if repo.startswith("https://github.com/"):
        repo = repo[len("https://github.com/"):].removesuffix(".git")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or ""):
        raise ErrorActualizacion("Repositorio no válido. Escríbelo como usuario/repositorio (ej. alejandro/PilotoPC).")
    rama = str(cfg_act.get("rama") or "main").strip()
    return (cfg_act.get("url_version") or URL_VERSION).format(repo=repo, rama=rama), \
        (cfg_act.get("url_zip") or URL_ZIP).format(repo=repo, rama=rama)


def version_remota(cfg_act: dict) -> str:
    url_version, _ = _urls(cfg_act)
    try:
        r = requests.get(url_version, timeout=15, headers={"Cache-Control": "no-cache"},
                         params={"nocache": int(time.time())})  # GitHub guarda copias unos minutos
    except requests.RequestException as e:
        raise ErrorActualizacion(f"Sin conexión con GitHub: {e.__class__.__name__}") from e
    if r.status_code == 404:
        raise ErrorActualizacion("No encuentro el repositorio (¿nombre correcto? ¿es público?).")
    r.raise_for_status()
    m = re.search(r'VERSION\s*=\s*["\']([^"\']+)["\']', r.text)
    if not m:
        raise ErrorActualizacion("El repositorio no tiene una versión válida.")
    return m.group(1)


def hay_actualizacion(cfg_act: dict) -> str | None:
    """Devuelve la versión nueva si es mayor que la instalada."""
    remota = version_remota(cfg_act)
    return remota if _tupla(remota) > _tupla(VERSION) else None


def descargar_e_instalar(cfg_act: dict, log=print) -> dict:
    """Descarga y copia la versión nueva. Devuelve qué dependencias hay que reinstalar."""
    _, url_zip = _urls(cfg_act)
    log("⬇ Descargando la versión nueva…")
    try:
        r = requests.get(url_zip, timeout=120, params={"nocache": int(time.time())})
        r.raise_for_status()
    except requests.RequestException as e:
        raise ErrorActualizacion(f"No se pudo descargar la actualización: {e}") from e
    try:   # en el disco de PilotoPC, no en el temporal de Windows (el C: puede estar lleno)
        temporal = Path(tempfile.mkdtemp(prefix="pilotopc_", dir=str(carpeta_temporal())))
    except OSError as e:
        raise ErrorActualizacion(consejo_lleno() if disco_lleno(e) else f"No pude preparar la actualización: {e}") from e
    try:
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            for nombre in z.namelist():  # protección contra rutas raras dentro del zip
                destino = (temporal / nombre).resolve()
                if temporal.resolve() not in destino.parents and destino != temporal.resolve():
                    raise ErrorActualizacion("El zip descargado contiene rutas no válidas.")
            z.extractall(temporal)
        candidatos = [p.parent for p in temporal.glob("*/pilotopc.py")] + [p.parent for p in temporal.glob("pilotopc.py")]
        if not candidatos or not (candidatos[0] / "piloto" / "__init__.py").exists():
            raise ErrorActualizacion("La descarga no parece una versión de PilotoPC.")
        nuevo = candidatos[0]
        m = re.search(r'VERSION\s*=\s*["\']([^"\']+)["\']', (nuevo / "piloto" / "__init__.py").read_text(encoding="utf-8"))
        version_nueva = m.group(1) if m else "?"
        if _tupla(version_nueva) <= _tupla(VERSION):  # la caché de GitHub aún da la versión vieja: no tocar nada
            raise ErrorActualizacion(f"GitHub aún está preparando la versión nueva (la descarga trae la {version_nueva}); "
                                     "lo intentaré más tarde.")

        def igual(rel):
            a, b = RAIZ / rel, nuevo / rel
            return a.exists() and b.exists() and a.read_bytes() == b.read_bytes()

        cambios = {"pip": not igual("requirements.txt"), "npm": not igual("minecraft_bot/package.json"),
                   "version": version_nueva, "anterior": VERSION}
        # ¿Cabe? Si el disco se llenara a mitad de la copia quedaría una mezcla de versiones: mejor no empezar.
        a_copiar = sum(p.stat().st_size for p in nuevo.rglob("*")
                       if p.is_file() and not _preservado(p.relative_to(nuevo).as_posix()))
        hace_falta = 2 * a_copiar + 50 * 1024 ** 2   # archivos nuevos + copia de seguridad + margen
        queda = libre(RAIZ)
        if queda is not None and queda < hace_falta:
            raise ErrorActualizacion(f"No hay sitio para instalar la versión {version_nueva}. "
                                     + consejo_lleno([(unidad(RAIZ), queda)]))
        copia = COPIAS / f"{VERSION}_{time.strftime('%Y%m%d-%H%M%S')}"
        nuevos = set()
        for origen in nuevo.rglob("*"):
            if not origen.is_file():
                continue
            rel = origen.relative_to(nuevo).as_posix()
            if _preservado(rel):
                continue
            nuevos.add(rel)
            destino = RAIZ / rel
            if destino.exists():
                if destino.read_bytes() == origen.read_bytes():
                    continue
                (copia / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destino, copia / rel)
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origen, destino)
        # quitar archivos de código que ya no existen en la versión nueva
        for carpeta in SINCRONIZAR:
            base = RAIZ / carpeta
            if not base.exists():
                continue
            for viejo in base.rglob("*"):
                rel = viejo.relative_to(RAIZ).as_posix()
                if viejo.is_file() and rel not in nuevos and not _preservado(rel):
                    (copia / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(viejo), str(copia / rel))
        _limpiar_copias()
        log(f"✅ Código actualizado a la versión {version_nueva} (copia de la anterior en .copia_seguridad).")
        return cambios
    except OSError as e:
        if disco_lleno(e):
            raise ErrorActualizacion(consejo_lleno()) from e
        raise
    finally:
        shutil.rmtree(temporal, ignore_errors=True)


def _limpiar_copias(maximo: int = 5):
    if not COPIAS.exists():
        return
    viejas = sorted((p for p in COPIAS.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime)
    for p in viejas[:-maximo]:
        shutil.rmtree(p, ignore_errors=True)


# ------------------------------------------------------- relanzar ----
def _python_consola() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        return str(exe.parent / "python.exe")
    return str(exe)


def _python_ventana() -> str:
    exe = Path(sys.executable)
    if sys.platform.startswith("win") and exe.name.lower() == "python.exe" and (exe.parent / "pythonw.exe").exists():
        return str(exe.parent / "pythonw.exe")
    return str(exe)


def relanzar(cambios: dict, abrir_ventana: bool = True, argumentos: list[str] | None = None):
    """Lanza un proceso aparte que espera a que se cierre esta app, instala
    dependencias si hace falta y vuelve a abrir PilotoPC (con `argumentos`)."""
    args = [_python_consola(), "-m", "piloto.actualizar", "--finalizar", str(os.getpid()),
            json.dumps({**cambios, "abrir": abrir_ventana, "argumentos": argumentos or []})]
    flags = 0
    if sys.platform.startswith("win"):
        flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    subprocess.Popen(args, cwd=str(RAIZ), creationflags=flags, close_fds=True,
                     start_new_session=not sys.platform.startswith("win"))


def _esperar_proceso(pid: int, segundos: float = 30):
    fin = time.time() + segundos
    if sys.platform.startswith("win"):
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if h:
            ctypes.windll.kernel32.WaitForSingleObject(h, int(segundos * 1000))
            ctypes.windll.kernel32.CloseHandle(h)
        return
    while time.time() < fin:
        try:
            os.kill(pid, 0)
        except OSError:
            return
        time.sleep(0.3)


# Sin ventanas negras de consola mientras se instalan las librerías
_SIN_CONSOLA = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0


def _finalizar(pid: int, cambios: dict):
    _esperar_proceso(pid)
    time.sleep(0.5)
    notas = []
    if cambios.get("pip"):
        r = subprocess.run([_python_consola(), "-m", "pip", "install", "-r", str(RAIZ / "requirements.txt"),
                            "--disable-pip-version-check", "-q", "--no-cache-dir"], capture_output=True, text=True,
                           creationflags=_SIN_CONSOLA, env=entorno_pip())
        limpiar_temporal()
        salida = (r.stderr or r.stdout or "")
        if r.returncode == 0:
            notas.append("librerías actualizadas")
        elif disco_lleno(salida):
            notas.append("no se pudieron instalar las librerías nuevas: " + consejo_lleno())
        else:
            notas.append("fallo al actualizar librerías: " + salida[-300:])
        if r.returncode == 0:
            from .reparar import marcar
            marcar()     # si falló, PilotoPC lo reintentará al abrirse (piloto/reparar.py)
    if cambios.get("npm"):
        from .util import RUTAS_NPM, buscar_programa
        npm = buscar_programa("npm", RUTAS_NPM)
        if npm:
            r = subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=str(RAIZ / "minecraft_bot"),
                               capture_output=True, text=True, creationflags=_SIN_CONSOLA)
            notas.append("bot de Minecraft actualizado" if r.returncode == 0 else "fallo en npm install")
    MARCA.write_text(json.dumps({"version": cambios.get("version"), "anterior": cambios.get("anterior"),
                                 "notas": notas}, ensure_ascii=False), encoding="utf-8")
    if cambios.get("abrir", True):
        flags = subprocess.DETACHED_PROCESS if sys.platform.startswith("win") else 0
        extra = [str(a) for a in cambios.get("argumentos") or [] if str(a).startswith("--")]
        subprocess.Popen([_python_ventana(), str(RAIZ / "pilotopc.py"), *extra], cwd=str(RAIZ), creationflags=flags,
                         close_fds=True)


def leer_marca() -> dict | None:
    """Tras reiniciar, devuelve la info de la actualización recién instalada (una sola vez)."""
    if not MARCA.exists():
        return None
    try:
        datos = json.loads(MARCA.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        datos = None
    try:
        MARCA.unlink()
    except OSError:
        pass
    return datos


if __name__ == "__main__" and len(sys.argv) >= 4 and sys.argv[1] == "--finalizar":
    _finalizar(int(sys.argv[2]), json.loads(sys.argv[3]))
