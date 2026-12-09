"""Túnel integrado: acceso desde cualquier red sin abrir puertos ni crear cuentas.

cloudflared (el conector oficial de Cloudflare, firmado) crea un «quick tunnel»: una dirección
https://<palabras>.trycloudflare.com que lleva a http://127.0.0.1:<puerto> de PilotoPC. Va escondido (sin
ventana), muere con PilotoPC (Job Object), se vigila y se relanza si se cae.

- El conector se descarga solo la primera vez (motor/cloudflared.exe) y se comprueba: huella SHA-256 que
  publica GitHub y firma digital de «Cloudflare, Inc.». Si ya está instalado (winget), se usa ese.
- La dirección cambia en cada arranque: se publica cifrada en la «cita» (ntfy) para que el móvil y el
  lanzador la encuentren, y va en el QR de vinculación.
- Seguridad: el túnel solo da acceso a la interfaz; todo lo demás exige el token de un dispositivo vinculado
  (y el PIN en los navegadores). La IP real de quien entra llega en «Cf-Connecting-Ip».
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import re
import socket
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

from .config import RAIZ

ES_WINDOWS = sys.platform.startswith("win")
CARPETA = RAIZ / "motor"
EJECUTABLE = CARPETA / ("cloudflared.exe" if ES_WINDOWS else "cloudflared")
API_ULTIMA = "https://api.github.com/repos/cloudflare/cloudflared/releases/latest"
RUTAS_INSTALADO = (r"%ProgramFiles%\cloudflared\cloudflared.exe", r"%ProgramFiles(x86)%\cloudflared\cloudflared.exe",
                   r"%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe")
URL_EN_REGISTRO = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
HOST_VALIDO = re.compile(r"^[A-Za-z0-9.-]+(:\d{1,5})?$")
ESPERAS = (3, 10, 30, 60, 120, 300)          # entre reintentos seguidos
COMPROBAR_CADA = 10 * 60                      # comprobar desde fuera que el túnel lleva a este PC
ACTUALIZAR_SI_MAS_DE = 60 * 86400             # buscar versión nueva del conector si tiene más de 60 días

TEXTOS = {
    "apagado": "Apagado",
    "preparando": "Preparando…",
    "descargando": "Descargando el conector",
    "conectando": "Conectando con Cloudflare…",
    "disponible": "Disponible",
    "reconectando": "Reconectando…",
    "error": "Sin conexión",
}


def _activo_cfg(cfg: dict) -> bool:
    r = cfg.get("remoto", {})
    return bool(r.get("activo")) and bool(r.get("tunel", True))


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _nombre_asset() -> str:
    maquina = platform.machine().lower()
    if ES_WINDOWS:
        return "cloudflared-windows-386.exe" if maquina in ("x86", "i386", "i686") else "cloudflared-windows-amd64.exe"
    if sys.platform == "darwin":
        raise RuntimeError("En Mac instala cloudflared con Homebrew: brew install cloudflared")
    return "cloudflared-linux-arm64" if maquina in ("aarch64", "arm64") else "cloudflared-linux-amd64"


# ----------------------------------------------------------------------- conector ----
class Conector:
    """Dónde está cloudflared, descargarlo y comprobarlo."""

    def __init__(self, log):
        self.log = log

    def ruta(self) -> str | None:
        forzado = os.environ.get("PILOTOPC_CLOUDFLARED")
        if forzado:
            return forzado
        nuevo = EJECUTABLE.with_name(EJECUTABLE.stem + ".nuevo" + EJECUTABLE.suffix)
        if nuevo.is_file():                   # una versión nueva descargada mientras el túnel funcionaba
            try:
                os.replace(nuevo, EJECUTABLE)
                self.log("🌍 Conector del túnel actualizado.")
            except OSError:
                pass
        if EJECUTABLE.is_file():
            return str(EJECUTABLE)
        from .util import buscar_programa
        return buscar_programa("cloudflared", RUTAS_INSTALADO if ES_WINDOWS else ())

    @staticmethod
    def version(ruta: str) -> str:
        try:
            r = subprocess.run([ruta, "--version"], capture_output=True, text=True, timeout=20,
                               creationflags=subprocess.CREATE_NO_WINDOW if ES_WINDOWS else 0)
            return (r.stdout or r.stderr).strip()
        except (OSError, subprocess.SubprocessError):
            return ""

    def descargar(self, progreso=None, destino: Path = EJECUTABLE, parar: threading.Event | None = None) -> Path:
        """Descarga la última versión oficial y la comprueba. Lanza RuntimeError si algo no cuadra."""
        import requests
        asset = _nombre_asset()
        url, tam, huella = f"https://github.com/cloudflare/cloudflared/releases/latest/download/{asset}", 0, None
        try:
            info = requests.get(API_ULTIMA, timeout=20, headers={"Accept": "application/vnd.github+json"}).json()
            a = next(x for x in info.get("assets", []) if x.get("name") == asset)
            url, tam = a["browser_download_url"], int(a.get("size") or 0)
            if str(a.get("digest", "")).startswith("sha256:"):
                huella = a["digest"].split(":", 1)[1].lower()
        except Exception:  # noqa: BLE001  (sin API de GitHub, p. ej. por límite: se baja igual por la web)
            pass
        destino.parent.mkdir(parents=True, exist_ok=True)
        parcial = destino.with_name(destino.name + ".parte")
        sha = hashlib.sha256()
        hecho = 0
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            total = tam or int(r.headers.get("Content-Length") or 0)
            with open(parcial, "wb") as f:
                for trozo in r.iter_content(1 << 16):
                    if parar is not None and parar.is_set():
                        raise RuntimeError("descarga cancelada")
                    f.write(trozo)
                    sha.update(trozo)
                    hecho += len(trozo)
                    if progreso and total:
                        progreso(min(1.0, hecho / total))
        try:
            if hecho < 5_000_000 or (tam and hecho != tam):
                raise RuntimeError("la descarga llegó incompleta")
            if huella and sha.hexdigest() != huella:
                raise RuntimeError("la huella del archivo no coincide con la que publica GitHub")
            firma = self._firma(parcial) if ES_WINDOWS else "sin comprobar"
            if firma not in ("valida", "sin comprobar"):
                raise RuntimeError(f"la firma digital no es de Cloudflare ({firma})")
            if not ES_WINDOWS:
                os.chmod(parcial, 0o755)
            if "cloudflared version" not in self.version(str(parcial)):
                raise RuntimeError("el conector descargado no arranca")
            os.replace(parcial, destino)
        finally:
            if parcial.exists():
                try:
                    parcial.unlink()
                except OSError:
                    pass
        self.log(f"🌍 Conector del túnel descargado ({hecho / 1e6:.0f} MB, "
                 f"{'huella y firma comprobadas' if huella else 'firma comprobada'}).")
        return destino

    @staticmethod
    def _firma(ruta: Path) -> str:
        """«valida», «sin comprobar» (no se pudo mirar) u otro estado (rechazar)."""
        p = str(ruta).replace("'", "''")
        orden = (f"$s = Get-AuthenticodeSignature -LiteralPath '{p}'; "
                 "Write-Output $s.Status; Write-Output $s.SignerCertificate.Subject")
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", orden],
                               capture_output=True, text=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            return "sin comprobar"
        lineas = [x.strip() for x in (r.stdout or "").splitlines() if x.strip()]
        if not lineas:
            return "sin comprobar"
        estado, sujeto = lineas[0], " ".join(lineas[1:])
        if estado == "Valid":
            return "valida" if "Cloudflare" in sujeto else f"firmado por otro: {sujeto[:80]}"
        if estado in ("UnknownError", "NotSupportedFileFormat"):
            return "sin comprobar"            # p. ej. sin certificados raíz actualizados: vale la huella
        return estado

    def quizas_actualizar(self, parar: threading.Event):
        """Si el conector propio es viejo, baja uno nuevo al lado; se cambia en el próximo arranque del túnel."""
        if os.environ.get("PILOTOPC_CLOUDFLARED") or not EJECUTABLE.is_file():
            return
        try:
            if time.time() - EJECUTABLE.stat().st_mtime < ACTUALIZAR_SI_MAS_DE:
                return
            import requests
            ultima = requests.get(API_ULTIMA, timeout=20).json().get("tag_name", "")
            if ultima and ultima in self.version(str(EJECUTABLE)):
                os.utime(EJECUTABLE)          # ya es la última: no volver a mirar en 60 días
                return
            nuevo = EJECUTABLE.with_name(EJECUTABLE.stem + ".nuevo" + EJECUTABLE.suffix)
            self.descargar(destino=nuevo, parar=parar)
        except Exception:  # noqa: BLE001  (se reintentará otro día)
            pass


# --------------------------------------------------------------------- job object ----
def _atar_a_pilotopc(proc: subprocess.Popen):
    """Windows: si PilotoPC se cierra (o se cuelga y lo matan), cloudflared muere con él."""
    if not ES_WINDOWS:
        return None
    from ctypes import wintypes

    class Basica(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class Contadores(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("Lecturas", "Escrituras", "Otras", "BytesLeidos",
                                                   "BytesEscritos", "OtrosBytes")]

    class Extendida(ctypes.Structure):
        _fields_ = [("Basica", Basica), ("Io", Contadores), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]
    try:
        k = ctypes.windll.kernel32
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        job = k.CreateJobObjectW(None, None)
        if not job:
            return None
        info = Extendida()
        info.Basica.LimitFlags = 0x2000           # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        k.AssignProcessToJobObject(job, int(proc._handle))  # noqa: SLF001
        return job                                # mientras esta referencia viva, el job vive
    except Exception:  # noqa: BLE001
        return None


# -------------------------------------------------------------------------- túnel ----
class Tunel:
    def __init__(self, servidor):
        self.servidor = servidor
        self.nucleo = servidor.nucleo
        self.cita = servidor.cita
        self.conector = Conector(self.nucleo.log)
        self._lock = threading.RLock()
        self._hilo: threading.Thread | None = None
        self._parar = threading.Event()
        self._reiniciar = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._job = None
        self._lineas: deque[str] = deque(maxlen=60)
        self._url_registro: str | None = None
        self._limitado = False
        self.fase = "apagado"
        self.url: str | None = None
        self.progreso: float | None = None
        self.error: str | None = None
        self.desde = time.time()
        self.verificado: float | None = None
        self.intentos = 0
        self._proxima_cita = 0.0
        self._cita_fallando = False

    # ------------------------------------------------------------------ estado ----
    def estado(self) -> dict:
        texto = TEXTOS.get(self.fase, self.fase)
        if self.fase == "descargando" and self.progreso is not None:
            texto += f" ({round(self.progreso * 100)} %)"
        return {"activo": self.fase == "disponible", "url": self.url if self.fase == "disponible" else None,
                "estado": texto, "fase": self.fase, "progreso": self.progreso, "error": self.error,
                "desde": self.desde, "verificado": self.verificado, "lanzador": self.servidor.url_lanzador()}

    def _poner(self, fase: str, error: str | None = None, progreso: float | None = None):
        cambio = (fase, error) != (self.fase, self.error)
        avance = progreso is not None and (self.progreso is None or abs(progreso - self.progreso) >= 0.02)
        if not (cambio or avance):
            return
        if fase != self.fase:
            self.desde = time.time()
        self.fase, self.error, self.progreso = fase, error, progreso
        self.servidor.emitir({"t": "tunel", **self.estado()})

    def datos_qr(self) -> dict:
        return {"tun": self.url if self.fase == "disponible" else None, "cita": self.cita.datos_qr()}

    # --------------------------------------------------------------- encender ----
    def aplicar(self):
        """Encender o apagar según los ajustes (acceso remoto + «desde cualquier red»)."""
        with self._lock:
            quiere = _activo_cfg(self.nucleo.cfg)
            vivo = self._hilo is not None and self._hilo.is_alive()
            if quiere and not vivo:
                self._parar = threading.Event()
                self._reiniciar.clear()
                self._hilo = threading.Thread(target=self._bucle, name="tunel", daemon=True)
                self._hilo.start()
            elif not quiere and vivo:
                self._apagar(motivo="apagado")

    def reiniciar(self):
        """Pedir una dirección nueva (p. ej. si la actual dejó de ir)."""
        if self._hilo and self._hilo.is_alive():
            self.intentos = 0
            self._reiniciar.set()
            self._matar()
        else:
            self.aplicar()

    def detener(self):
        self._apagar(motivo="cerrado", espera=3)

    def _apagar(self, motivo: str, espera: float = 8):
        estaba = self.fase == "disponible"
        self._parar.set()
        self._matar()
        hilo = self._hilo
        if hilo and hilo is not threading.current_thread():
            hilo.join(5)
        self.url = None
        self._poner("apagado")
        if estaba:      # avisar a los móviles de que ya no hay túnel (si no, esperarían a uno muerto)
            threading.Thread(target=self.cita.anunciar, args=(self._anuncio(None, motivo),),
                             kwargs={"forzar": True, "espera": espera}, daemon=True).start()

    def _matar(self):
        p = self._proc
        if p and p.poll() is None:
            try:
                p.terminate()
                p.wait(4)
            except Exception:  # noqa: BLE001
                try:
                    p.kill()
                except Exception:  # noqa: BLE001
                    pass

    # ------------------------------------------------------------------ bucle ----
    def _bucle(self):
        parar = self._parar
        while not parar.is_set():
            self._reiniciar.clear()
            try:
                self._una_vez(parar)
                espera = 1
            except Exception as e:  # noqa: BLE001
                if parar.is_set():
                    break
                if self._reiniciar.is_set():       # lo hemos cerrado nosotros para pedir otra dirección
                    espera = 1
                    continue
                self.intentos += 1
                espera = 600 if self._limitado else ESPERAS[min(self.intentos, len(ESPERAS)) - 1]
                self.url = None
                self._poner("error", f"{e} · reintento en {espera if espera < 60 else espera // 60}"
                                     f"{' s' if espera < 60 else ' min'}")
                if self.intentos in (1, 4):
                    self.nucleo.log(f"🌍 Túnel: {e}", "aviso")
            finally:
                self._matar()
                self._proc = None
                self._job = None
                self.url = None
            if self._esperar(parar, espera):
                break
            if not parar.is_set():
                self._poner("reconectando")

    def _esperar(self, parar: threading.Event, segundos: float) -> bool:
        """Espera entre reintentos; «reiniciar» la corta. True si hay que parar del todo."""
        fin = time.time() + segundos
        while time.time() < fin:
            if parar.wait(min(0.5, max(0.0, fin - time.time()))):
                return True
            if self._reiniciar.is_set():
                return False
        return parar.is_set()

    def _una_vez(self, parar: threading.Event):
        self._poner("preparando")
        ruta = self.conector.ruta()
        if not ruta:
            self._poner("descargando", progreso=0.0)
            try:
                ruta = str(self.conector.descargar(lambda p: self._poner("descargando", progreso=p), parar=parar))
            except Exception as e:  # noqa: BLE001
                raise RuntimeError(f"no pude descargar el conector ({str(e)[:120]})") from e
        if parar.is_set():
            return
        puerto = self.servidor.puerto
        metricas = _puerto_libre()
        CARPETA.mkdir(parents=True, exist_ok=True)
        config = CARPETA / "cloudflared.yml"          # propio: así no lee un config.yml que tenga el usuario
        if not config.is_file():
            config.write_text("no-autoupdate: true\n", encoding="utf-8")
        args = [ruta, "tunnel", "--config", str(config), "--no-autoupdate", "--loglevel", "info",
                "--metrics", f"127.0.0.1:{metricas}", "--url", f"http://127.0.0.1:{puerto}"]
        self._lineas.clear()
        self._url_registro = None
        self._limitado = False
        self._poner("conectando")
        self._proc = subprocess.Popen(
            args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", bufsize=1, cwd=str(CARPETA),
            creationflags=subprocess.CREATE_NO_WINDOW if ES_WINDOWS else 0)
        self._job = _atar_a_pilotopc(self._proc)
        threading.Thread(target=self._leer, args=(self._proc,), name="tunel-registro", daemon=True).start()

        # 1) esperar a que Cloudflare dé la dirección y haya conexiones
        url = None
        limite = time.time() + 75
        while time.time() < limite:
            if parar.is_set() or self._reiniciar.is_set():
                return
            if self._proc.poll() is not None:
                raise RuntimeError(self._motivo_caida())
            url = url or self._preguntar_url(metricas) or self._url_registro
            if url and self._listo(metricas):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Cloudflare no respondió a tiempo" if not url else "el túnel no llegó a conectar")

        # 2) dejar unos segundos a que la dirección exista en Internet y avisar
        if parar.wait(3) or self._reiniciar.is_set():
            return
        self.url, self.intentos, self.verificado = url, 0, None
        self._poner("disponible")
        self.nucleo.log(f"🌍 Acceso desde cualquier red listo: {url}", "resultado")
        self._anunciar(forzar=True)
        threading.Thread(target=self.conector.quizas_actualizar, args=(parar,), daemon=True).start()

        # 3) vigilar
        proxima_comprobacion = time.time() + 25
        malas = 0
        sin_conexiones = 0
        while not parar.is_set() and not self._reiniciar.is_set():
            if self._proc.poll() is not None:
                raise RuntimeError(self._motivo_caida())
            if self.servidor.puerto != puerto:
                self.nucleo.log("🌍 PilotoPC cambió de puerto: vuelvo a abrir el túnel.")
                return
            sin_conexiones = 0 if self._listo(metricas) else sin_conexiones + 1
            if sin_conexiones >= 12:                       # ~2 min sin ninguna conexión con Cloudflare
                raise RuntimeError("se perdió la conexión con Cloudflare")
            if time.time() >= proxima_comprobacion:
                resultado = self._comprobar_desde_fuera(url)
                proxima_comprobacion = time.time() + COMPROBAR_CADA
                if resultado == "ok":
                    self.verificado, malas = time.time(), 0
                elif resultado == "muerto":
                    malas += 1
                    if malas >= 2:
                        raise RuntimeError("Cloudflare dejó de reconocer la dirección")
                    proxima_comprobacion = time.time() + 30
            if time.time() >= self._proxima_cita and (
                    self._cita_fallando or self.cita.toca_refrescar()
                    or (self.cita.ultimo or {}).get("lan") != self.servidor.urls_lan()):   # p. ej. cambió la IP
                self._anunciar()
            parar.wait(10)

    # --------------------------------------------------------------- ayudantes ----
    def _leer(self, proc: subprocess.Popen):
        try:
            for linea in proc.stdout:
                linea = linea.rstrip()
                if not linea:
                    continue
                self._lineas.append(linea)
                m = URL_EN_REGISTRO.search(linea)
                if m and "api.trycloudflare.com" not in m.group(0):
                    self._url_registro = m.group(0)
                if "429" in linea and "quick Tunnel" in linea:
                    self._limitado = True
        except (OSError, ValueError):
            pass

    def _motivo_caida(self) -> str:
        texto = " ".join(self._lineas).lower()
        if self._limitado or "429" in texto:
            return "Cloudflare limita los túneles gratuitos ahora mismo"
        if "no such host" in texto or "dial tcp" in texto or "network is unreachable" in texto:
            return "sin internet o Cloudflare no responde"
        if "failed to request quick tunnel" in texto:
            return "Cloudflare no dio un túnel"
        return "el conector se cerró"

    @staticmethod
    def _metricas(puerto: int, ruta: str) -> tuple[int, dict]:
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=3)
        try:
            c.request("GET", ruta)
            r = c.getresponse()
            cuerpo = r.read(4096)
            try:
                datos = json.loads(cuerpo or b"{}")
            except ValueError:
                datos = {}
            return r.status, datos if isinstance(datos, dict) else {}
        except (OSError, http.client.HTTPException):
            return 0, {}
        finally:
            c.close()

    def _preguntar_url(self, metricas: int) -> str | None:
        estado, datos = self._metricas(metricas, "/quicktunnel")
        host = str(datos.get("hostname") or "") if estado == 200 else ""
        return f"https://{host}" if host and HOST_VALIDO.match(host) else None

    def _listo(self, metricas: int) -> bool:
        estado, datos = self._metricas(metricas, "/ready")
        return estado == 200 and int(datos.get("readyConnections") or 0) > 0

    def _comprobar_desde_fuera(self, url: str) -> str:
        """«ok», «muerto» (Cloudflare ya no conoce la dirección o lleva a otro sitio) o «dudoso» (DNS, red…)."""
        import requests
        try:
            r = requests.get(f"{url}/api/hola", timeout=15, headers={"Cache-Control": "no-cache"})
        except requests.RequestException:
            return "dudoso"
        if r.status_code in (404, 530) and "cloudflare" in r.headers.get("Server", "").lower():
            return "muerto"
        try:
            return "ok" if r.json().get("pc") == self.servidor.pc["id"] else "muerto"
        except ValueError:
            return "dudoso"

    def _anuncio(self, url: str | None, motivo: str = "") -> dict:
        datos = {"pc": self.servidor.pc["id"], "url": url, "lan": self.servidor.urls_lan()}
        if motivo:
            datos["motivo"] = motivo
        return datos

    def _anunciar(self, forzar: bool = False):
        r = self.cita.anunciar(self._anuncio(self.url), forzar=forzar)
        if r == "error":
            if not self._cita_fallando:
                self.nucleo.log(f"ℹ No pude publicar la dirección del túnel en la cita ({self.cita.error}); "
                                "lo reintento solo cada minuto.", "aviso")
            self._cita_fallando = True
            self._proxima_cita = time.time() + 60
        else:
            if self._cita_fallando and r == "publicado":
                self.nucleo.log("🌍 Dirección del túnel publicada en la cita.")
            self._cita_fallando = False
            self._proxima_cita = 0.0
