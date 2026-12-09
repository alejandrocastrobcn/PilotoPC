"""Motor de IA integrado: Ollama trabajando escondido dentro de PilotoPC.

En vez de la app de Ollama (icono de la llama, ventana de chat y arranque propio con Windows), PilotoPC
lanza `ollama serve` sin ventana, lo configura para gastar menos memoria de la gráfica y lo apaga al salir.
Así solo existe una app: PilotoPC. Se puede desactivar en Ajustes (llm.motor_integrado = false).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import urlparse

import requests

from .config import CARPETA_DATOS, CARPETA_REGISTROS
from .util import RUTAS_OLLAMA, buscar_programa

ES_WINDOWS = sys.platform.startswith("win")
ARCHIVO_PID = CARPETA_DATOS / "motor_ia.pid"
COPIA_AUTOARRANQUE = CARPETA_DATOS / "ollama_autoarranque"   # lo que quitamos, por si quieres devolverlo
NOMBRES_APP_OLLAMA = {"ollama app.exe", "ollama app"}          # la app con icono (el servidor es ollama.exe)

_proceso: subprocess.Popen | None = None
_lock = threading.RLock()
_autoarranque_revisado = False


# --------------------------------------------------------------------------------------- utilidades ----
def _base(cfg_llm: dict) -> str:
    return (cfg_llm.get("url") or "http://localhost:11434").rstrip("/")


def _host_puerto(cfg_llm: dict) -> tuple[str, int]:
    u = urlparse(_base(cfg_llm))
    return (u.hostname or "127.0.0.1"), (u.port or 11434)


def _es_local(cfg_llm: dict) -> bool:
    return _host_puerto(cfg_llm)[0] in ("localhost", "127.0.0.1", "::1")


def integrado(cfg_llm: dict) -> bool:
    """¿Debe PilotoPC encargarse él mismo de Ollama?"""
    return (cfg_llm.get("backend", "ollama") == "ollama" and bool(cfg_llm.get("motor_integrado", True))
            and _es_local(cfg_llm))


def responde(cfg_llm: dict, espera: float = 2.0) -> bool:
    s = requests.Session()
    s.trust_env = False
    try:
        return s.get(_base(cfg_llm) + "/api/version", timeout=espera).ok
    except requests.RequestException:
        return False


def _psutil():
    try:
        import psutil
        return psutil
    except ImportError:
        return None


# ------------------------------------------------------------------ la app de Ollama (icono y ventana) ----
def procesos_app_ollama() -> list:
    ps = _psutil()
    if ps is None:
        return []
    encontrados = []
    for p in ps.process_iter(["name"]):
        try:
            if (p.info.get("name") or "").lower() in NOMBRES_APP_OLLAMA:
                encontrados.append(p)
        except (ps.NoSuchProcess, ps.AccessDenied):
            continue
    return encontrados


def _matar_arbol(proc, ps) -> None:
    try:
        hijos = proc.children(recursive=True)
    except (ps.NoSuchProcess, ps.AccessDenied):
        hijos = []
    for p in [*hijos, proc]:
        try:
            p.kill()
        except (ps.NoSuchProcess, ps.AccessDenied):
            pass
    ps.wait_procs([*hijos, proc], timeout=5)


def cerrar_app_ollama(cfg_llm: dict, log) -> bool:
    """Cierra la app de Ollama (icono + su servidor) para que PilotoPC lleve el motor él solo."""
    ps = _psutil()
    apps = procesos_app_ollama()
    if not apps or ps is None:
        return False
    for p in apps:
        _matar_arbol(p, ps)
    for _ in range(25):  # que suelte el puerto
        if not responde(cfg_llm, 0.5):
            break
        time.sleep(0.2)
    log("🦙 La IA ahora trabaja dentro de PilotoPC: he cerrado la app de Ollama (icono y ventana).")
    return True


def _carpeta_inicio() -> str:
    return os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")


def quitar_autoarranque(log) -> bool:
    """Que Ollama no se abra solo al encender Windows (lo abre PilotoPC cuando hace falta).
    Guarda lo que quita en datos/ollama_autoarranque para poder devolverlo."""
    if not ES_WINDOWS:
        return False
    quitado = False
    COPIA_AUTOARRANQUE.mkdir(parents=True, exist_ok=True)
    carpeta = _carpeta_inicio()
    try:
        for nombre in os.listdir(carpeta):
            if nombre.lower().startswith("ollama") and nombre.lower().endswith(".lnk"):
                shutil.move(os.path.join(carpeta, nombre), str(COPIA_AUTOARRANQUE / nombre))
                quitado = True
    except OSError:
        pass
    try:
        import winreg
        ruta = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ruta, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            valores, i = [], 0
            while True:
                try:
                    valores.append(winreg.EnumValue(k, i))
                    i += 1
                except OSError:
                    break
            guardados = {}
            for nombre, dato, _tipo in valores:
                if "ollama" in str(dato).lower() and nombre != "PilotoPC":
                    guardados[nombre] = dato
                    winreg.DeleteValue(k, nombre)
            if guardados:
                archivo = COPIA_AUTOARRANQUE / "registro_run.json"
                previos = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else {}
                archivo.write_text(json.dumps({**previos, **guardados}, ensure_ascii=False), encoding="utf-8")
                quitado = True
    except OSError:
        pass
    if quitado:
        log("🦙 Ollama ya no se abre solo con Windows: lo enciende PilotoPC cuando hace falta.")
    return quitado


def devolver_autoarranque(log=None) -> bool:
    """Deshace quitar_autoarranque (si desactivas el motor integrado)."""
    if not ES_WINDOWS or not COPIA_AUTOARRANQUE.exists():
        return False
    devuelto = False
    for f in COPIA_AUTOARRANQUE.glob("*.lnk"):
        try:
            shutil.move(str(f), os.path.join(_carpeta_inicio(), f.name))
            devuelto = True
        except OSError:
            pass
    archivo = COPIA_AUTOARRANQUE / "registro_run.json"
    if archivo.exists():
        try:
            import winreg
            datos = json.loads(archivo.read_text(encoding="utf-8"))
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                                winreg.KEY_SET_VALUE) as k:
                for nombre, dato in datos.items():
                    winreg.SetValueEx(k, nombre, 0, winreg.REG_SZ, dato)
            archivo.unlink()
            devuelto = True
        except (OSError, ValueError):
            pass
    if devuelto and log:
        log("🦙 Ollama vuelve a abrirse solo con Windows.")
    return devuelto


# --------------------------------------------------------------------------- encender y apagar ----
def _entorno(cfg_llm: dict) -> dict:
    env = dict(os.environ)
    host, puerto = _host_puerto(cfg_llm)
    env["OLLAMA_HOST"] = f"127.0.0.1:{puerto}"
    # Atención rápida + memoria de contexto a la mitad (q8_0): cabe más en la gráfica, casi sin perder calidad.
    env.setdefault("OLLAMA_FLASH_ATTENTION", "1")
    env.setdefault("OLLAMA_KV_CACHE_TYPE", "q8_0")
    return env


def arrancar(cfg_llm: dict, log) -> bool:
    """Lanza `ollama serve` sin ventana. Devuelve True cuando responde."""
    global _proceso
    exe = buscar_programa("ollama", RUTAS_OLLAMA)
    if not exe:
        return False
    CARPETA_DATOS.mkdir(parents=True, exist_ok=True)
    CARPETA_REGISTROS.mkdir(parents=True, exist_ok=True)
    salida = open(CARPETA_REGISTROS / "motor_ia.log", "ab")
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": salida, "stderr": subprocess.STDOUT,
                "env": _entorno(cfg_llm), "close_fds": True}
    if ES_WINDOWS:
        kw["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    try:
        _proceso = subprocess.Popen([exe, "serve"], **kw)
    except OSError as e:
        log(f"⚠ No pude encender el motor de IA: {e}", "aviso")
        return False
    finally:
        salida.close()
    ARCHIVO_PID.write_text(str(_proceso.pid), encoding="utf-8")
    for _ in range(60):
        if responde(cfg_llm, 1.0):
            return True
        if _proceso.poll() is not None:
            log("⚠ El motor de IA se cerró al arrancar. Mira registros/motor_ia.log.", "aviso")
            return False
        time.sleep(0.5)
    return responde(cfg_llm, 2.0)


def asegurar(cfg_llm: dict, log=None) -> bool | None:
    """Deja el motor listo. None si PilotoPC no se encarga de Ollama (otro servidor, o desactivado)."""
    global _autoarranque_revisado
    log = log or (lambda *a, **k: None)
    if not integrado(cfg_llm):
        return None
    with _lock:
        if ES_WINDOWS:
            if not _autoarranque_revisado:
                _autoarranque_revisado = True
                try:
                    quitar_autoarranque(log)
                except Exception:  # noqa: BLE001 — nunca impedir que la IA arranque por esto
                    pass
            if procesos_app_ollama():
                cerrar_app_ollama(cfg_llm, log)
        if responde(cfg_llm):
            return True
        return arrancar(cfg_llm, log)


def nuestro() -> bool:
    """¿Hay un motor encendido por PilotoPC (en esta sesión o en una anterior que se cerró mal)?"""
    if _proceso is not None and _proceso.poll() is None:
        return True
    return ARCHIVO_PID.exists()


def parar(log=None) -> None:
    """Apaga el motor si lo encendió PilotoPC (al salir). Libera la memoria de la gráfica."""
    global _proceso
    with _lock:
        ps = _psutil()
        pid = None
        if _proceso is not None and _proceso.poll() is None:
            pid = _proceso.pid
        elif ARCHIVO_PID.exists():
            try:
                pid = int(ARCHIVO_PID.read_text(encoding="utf-8").strip())
            except (OSError, ValueError):
                pid = None
        if pid and ps is not None:
            try:
                p = ps.Process(pid)
                if "ollama" in (p.name() or "").lower():
                    _matar_arbol(p, ps)
                    if log:
                        log("🦙 Motor de IA apagado.")
            except (ps.NoSuchProcess, ps.AccessDenied):
                pass
        elif _proceso is not None and _proceso.poll() is None:
            _proceso.kill()
        _proceso = None
        try:
            ARCHIVO_PID.unlink()
        except OSError:
            pass
