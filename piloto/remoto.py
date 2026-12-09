"""Control remoto desde el móvil.

Levanta un pequeño servidor web en tu PC (solo si lo activas). Desde el
navegador del móvil, conectado a la misma WiFi, abres la dirección que muestra
PilotoPC, metes el PIN y ya puedes mandar órdenes, ver el registro y la
pantalla, o detenerlo. Se puede "Añadir a pantalla de inicio" como una app.
"""
from __future__ import annotations

import hmac
import json
import mimetypes
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import VERSION
from .util import abrir_mss, imagen_a_jpeg

WEB = Path(__file__).resolve().parent / "web"
APK = WEB.parent.parent / "movil" / "PilotoPC.apk"            # la app de Android, se actualiza con PilotoPC
APK_VERSION = APK.with_name("version.json")
PUERTO_DESCUBRIR = 8766          # UDP: la app del móvil pregunta "¿hay algún PilotoPC?" y respondemos
ARRANQUE = secrets.token_hex(4)  # cambia cada vez que se abre PilotoPC: el móvil sabe que debe empezar de cero


def ip_local() -> str:
    """IP del PC en la red local (no envía nada a Internet)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class ServidorRemoto:
    def __init__(self, nucleo):
        self.nucleo = nucleo
        self.httpd: ThreadingHTTPServer | None = None
        self.hilo: threading.Thread | None = None
        self._fallos = 0
        self._bloqueado_hasta = 0.0
        self._lock = threading.Lock()
        self._udp: socket.socket | None = None

    @property
    def cfg(self):
        return self.nucleo.cfg["remoto"]

    @property
    def activo(self) -> bool:
        return self.httpd is not None

    def url(self, con_pin: bool = False) -> str:
        u = f"http://{ip_local()}:{int(self.cfg.get('puerto', 8765))}/"
        if con_pin:
            u += f"?pin={self.cfg.get('pin')}"
        return u

    def iniciar(self):
        if self.httpd:
            return
        puerto = int(self.cfg.get("puerto", 8765))
        servidor = self

        class Manejador(_Manejador):
            remoto = servidor

        self.httpd = ThreadingHTTPServer(("0.0.0.0", puerto), Manejador)
        self.httpd.daemon_threads = True
        self.hilo = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.hilo.start()
        self._iniciar_descubrimiento()
        self.nucleo.log(f"📱 Control remoto activo: abre {self.url()} en el móvil (PIN {self.cfg.get('pin')})")

    def presentacion(self) -> dict:
        """Lo que puede saber cualquiera de la WiFi (sin PIN): que aquí hay un PilotoPC."""
        datos = {"app": "PilotoPC", "nombre": socket.gethostname(), "version": VERSION,
                 "puerto": int(self.cfg.get("puerto", 8765))}
        if APK.is_file():
            try:
                datos["app_android"] = json.loads(APK_VERSION.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return datos

    def _iniciar_descubrimiento(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", PUERTO_DESCUBRIR))
        except OSError:
            return  # sin descubrimiento automático: el móvil puede escribir la dirección a mano
        self._udp = s

        def escuchar():
            while self._udp is s:
                try:
                    datos, origen = s.recvfrom(256)
                except OSError:
                    return
                if datos.strip().startswith(b"PILOTOPC?"):
                    try:
                        s.sendto(json.dumps(self.presentacion()).encode("utf-8"), origen)
                    except OSError:
                        pass

        threading.Thread(target=escuchar, daemon=True).start()

    def detener(self):
        u, self._udp = self._udp, None
        if u:
            u.close()
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
            self.nucleo.log("📱 Control remoto desactivado.")

    def nuevo_pin(self) -> str:
        self.cfg["pin"] = f"{secrets.randbelow(10**6):06d}"
        self.nucleo.guardar_config()
        return self.cfg["pin"]

    # ------------------------------------------------------- seguridad ----
    def autorizado(self, pin: str | None) -> tuple[bool, str]:
        with self._lock:
            if time.time() < self._bloqueado_hasta:
                return False, "Demasiados intentos. Espera un minuto."
            ok = bool(pin) and hmac.compare_digest(str(pin), str(self.cfg.get("pin", "")))
            if ok:
                self._fallos = 0
                return True, ""
            self._fallos += 1
            if self._fallos >= 5:
                self._fallos = 0
                self._bloqueado_hasta = time.time() + 60
                self.nucleo.log("📱 ⚠ 5 PIN incorrectos desde el móvil: bloqueado 60 s.", "aviso")
            return False, "PIN incorrecto"


class _Manejador(BaseHTTPRequestHandler):
    remoto: ServidorRemoto = None  # type: ignore
    server_version = "PilotoPC"

    def log_message(self, *args):  # silenciar el registro por consola
        pass

    # ------------------------------------------------------------ util ----
    def _apk(self):
        if not APK.is_file():
            return self._json(404, {"error": "Este PC no tiene la app de Android"})
        datos = APK.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.android.package-archive")
        self.send_header("Content-Disposition", 'attachment; filename="PilotoPC.apk"')
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(datos)

    def _json(self, codigo: int, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _cuerpo(self) -> dict:
        largo = int(self.headers.get("Content-Length") or 0)
        if largo <= 0 or largo > 100_000:
            return {}
        try:
            return json.loads(self.rfile.read(largo).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}

    def _pin(self, consulta: dict) -> str | None:
        return self.headers.get("X-Pin") or (consulta.get("pin") or [None])[0]

    def _auth(self, consulta) -> bool:
        ok, motivo = self.remoto.autorizado(self._pin(consulta))
        if not ok:
            self._json(401, {"error": motivo})
        return ok

    def _archivo(self, nombre: str):
        ruta = (WEB / nombre).resolve()
        if WEB.resolve() not in ruta.parents or not ruta.is_file():
            self._json(404, {"error": "no encontrado"})
            return
        datos = ruta.read_bytes()
        tipo = mimetypes.guess_type(str(ruta))[0] or "application/octet-stream"
        if ruta.suffix == ".webmanifest":
            tipo = "application/manifest+json"
        self.send_response(200)
        self.send_header("Content-Type", tipo + ("; charset=utf-8" if tipo.startswith(("text/", "application/j")) else ""))
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(datos)

    # ----------------------------------------------------------- rutas ----
    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        n = self.remoto.nucleo
        if u.path in ("/", "/index.html"):
            return self._archivo("index.html")
        if u.path in ("/manifest.webmanifest", "/sw.js", "/icono.svg", "/icono.png"):
            return self._archivo(u.path.lstrip("/"))
        if u.path in ("/app.apk", "/PilotoPC.apk"):
            return self._apk()
        if u.path == "/api/hola":
            return self._json(200, self.remoto.presentacion())
        if u.path == "/api/estado":
            if not self._auth(q):
                return
            try:
                desde = int((q.get("desde") or ["0"])[0])
            except ValueError:
                desde = 0
            t = n.trabajo or {}
            return self._json(200, {
                "ocupado": n.ocupado,
                "trabajo": {"modo": t.get("modo"), "instruccion": t.get("instruccion")} if t else None,
                "modelo": n.cfg["llm"].get("modelo"),
                "registro": n.registro.desde(desde)[-300:],
                "tareas": [{"nombre": x["nombre"], "modo": x.get("modo")} for x in n.tareas],
                "captura": bool(self.remoto.cfg.get("permitir_captura", True)),
                "minecraft_submodo": n.cfg["minecraft"].get("submodo"),
                "version": VERSION,
                "arranque": ARRANQUE,
            })
        if u.path == "/api/captura":
            if not self._auth(q):
                return
            if not self.remoto.cfg.get("permitir_captura", True):
                return self._json(403, {"error": "La captura de pantalla está desactivada en el PC."})
            try:
                from PIL import Image
                with abrir_mss() as sct:
                    mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
                    shot = sct.grab(mon)
                img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
                img.thumbnail((1280, 1280))
                datos = imagen_a_jpeg(img, 60)
            except Exception as e:
                return self._json(500, {"error": f"No se pudo capturar la pantalla: {e}"})
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)
            return
        self._json(404, {"error": "no encontrado"})

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        n = self.remoto.nucleo
        if u.path == "/api/login":
            ok, motivo = self.remoto.autorizado(self._cuerpo().get("pin"))
            return self._json(200 if ok else 401, {"ok": ok, "error": motivo})
        if not self._auth(q):
            return
        if u.path == "/api/ejecutar":
            d = self._cuerpo()
            trabajo = {
                "modo": d.get("modo", "navegador"),
                "instruccion": str(d.get("instruccion", ""))[:4000],
                "repeticiones": _entero(d.get("repeticiones"), 1),
                "intervalo": _entero(d.get("intervalo"), 0),
                "simular": bool(d.get("simular")),
                "escuchar": bool(d.get("escuchar")),
                "url_inicial": str(d.get("url_inicial", ""))[:500],
                "origen": "movil",
            }
            n.log(f"📱 Orden desde el móvil ({trabajo['modo']}): {trabajo['instruccion'][:100]}")
            error = n.ejecutar(trabajo)
            return self._json(200 if not error else 409, {"ok": not error, "error": error})
        if u.path == "/api/tarea":
            nombre = str(self._cuerpo().get("nombre", ""))
            n.log(f"📱 Tarea desde el móvil: {nombre}")
            error = n.ejecutar_tarea_guardada(nombre, origen="movil")
            return self._json(200 if not error else 409, {"ok": not error, "error": error})
        if u.path == "/api/diagnostico":
            n.log("📱 Comprobación pedida desde el móvil.")
            error = n.diagnosticar()
            return self._json(200 if not error else 409, {"ok": not error, "error": error})
        if u.path == "/api/detener":
            n.log("📱 Detener pedido desde el móvil.")
            n.detener()
            return self._json(200, {"ok": True})
        self._json(404, {"error": "no encontrado"})


def _entero(v, defecto):
    try:
        return int(v)
    except (TypeError, ValueError):
        return defecto
