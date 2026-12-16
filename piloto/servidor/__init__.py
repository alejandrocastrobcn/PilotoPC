"""Servidor de PilotoPC 2.0 (aiohttp, en su propio hilo).

Sirve la interfaz (la misma para la ventana del PC, el móvil y el navegador de otro PC), la API REST y los
WebSockets (registro en vivo, pantalla, sonido). Quién puede entrar:
  · la ventana del propio PC, con un token local aleatorio que nunca sale del PC;
  · los dispositivos vinculados (QR), con su token — solo si el acceso remoto está activado.
"""
from __future__ import annotations

import asyncio
import os
import json
import secrets
import socket
import threading
import time
from pathlib import Path

from aiohttp import WSMsgType, web

from .. import VERSION
from ..config import CARPETA_DATOS
from .descubrir import Descubridor, ips_locales
from .dispositivos import Dispositivos
from .seguridad import Seguridad

WEB = Path(__file__).resolve().parent.parent / "web"
APK = WEB.parent.parent / "movil" / "PilotoPC.apk"
APK_VERSION = APK.with_name("version.json")
ORIGEN_APP_ANDROID = "https://appassets.androidplatform.net"
RUTAS_PUBLICAS = {"/api/hola", "/api/vincular"}
# lo único que puede pedir el lanzador web (otro origen): presentarse, canjear el código y comprobar su llave
RUTAS_LANZADOR = RUTAS_PUBLICAS | {"/api/sesion"}
RUTAS_SIN_PIN = ("/api/sesion", "/api/sesion/pin", "/api/sesion/salir")
LOCALES = ("127.0.0.1", "::1")
CSP = ("default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; "
       "style-src 'self' 'unsafe-inline'; script-src 'self'; worker-src 'self' blob:; font-src 'self' data:; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def identidad() -> dict:
    """Identificador estable de este PC (para que el móvil sepa que es «su» PC)."""
    archivo = CARPETA_DATOS / "identidad.json"
    try:
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        if datos.get("id"):
            return datos
    except (OSError, ValueError):
        pass
    datos = {"id": secrets.token_hex(8), "creado": time.time()}
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(json.dumps(datos), encoding="utf-8")
    return datos


class _Cliente:
    """Un WebSocket de eventos con su cola (si se atasca, se le pide que se resincronice)."""

    def __init__(self, ws: web.WebSocketResponse, quien: dict):
        self.ws = ws
        self.quien = quien
        self.cola: asyncio.Queue = asyncio.Queue(maxsize=2000)
        self.tarea: asyncio.Task | None = None

    async def escribir(self):
        try:
            while True:
                ev = await self.cola.get()
                await self.ws.send_str(json.dumps(ev, ensure_ascii=False))
        except (ConnectionResetError, RuntimeError, asyncio.CancelledError):
            pass

    def poner(self, ev: dict):
        try:
            self.cola.put_nowait(ev)
        except asyncio.QueueFull:
            while not self.cola.empty():
                self.cola.get_nowait()
            self.cola.put_nowait({"t": "resync"})


class Servidor:
    def __init__(self, nucleo, shell=None):
        self.nucleo = nucleo
        nucleo.servidor = self
        self.shell = shell                       # la app de escritorio (ocultar/mostrar ventana, salir…)
        self.token_local = secrets.token_urlsafe(32)
        self.arranque = secrets.token_hex(4)     # cambia en cada arranque: el móvil sabe que debe recargar
        self.pc = identidad()
        self.dispositivos = Dispositivos(CARPETA_DATOS / "dispositivos.json")
        self.seguridad = Seguridad(CARPETA_DATOS / "seguridad.json")
        self.dispositivos.al_cambiar_ip = self._al_cambiar_ip
        self.seguridad.oyentes.append(lambda ev: self.emitir({"t": "seguridad", "evento": ev}))
        from ..cita import Cita
        self.cita = Cita(CARPETA_DATOS / "cita.json", servidor=lambda: self.cfg_remoto.get("ntfy"), log=nucleo.log)
        self.descubridor = Descubridor(self.presentacion)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.hilo: threading.Thread | None = None
        self.runner: web.AppRunner | None = None
        self.sitio: web.TCPSite | None = None
        self.puerto: int | None = None
        self.host: str | None = None
        self.al_cambiar_puerto = None    # la ventana se recarga si el puerto cambia
        self._cerrojo_ajustes = threading.Lock()
        self.clientes: set[_Cliente] = set()
        self.extras: dict = {}                   # otros módulos (pantalla, túnel…) cuelgan aquí lo suyo
        self._listo = threading.Event()
        self._error: Exception | None = None
        self._limites: dict[str, list[float]] = {}
        self._enganchar_nucleo()
        from ..encender import Encendido
        from ..espacio import carpeta_temporal
        self.encendido = Encendido(carpeta_temporal,   # encender el PC desde el móvil (Wake-on-LAN)
                                   se_abre=lambda: nucleo.cfg.get("general", {}).get("iniciar_con_windows", True))
        from ..tunel import Tunel
        self.tunel = Tunel(self)
        self.extras["tunel"] = self.tunel
        from .. import extras
        extras.crear(self)                       # avisos, portapapeles, botones, archivos, macros, programador

    # ---------------------------------------------------------------- propiedades ----
    @property
    def cfg_remoto(self) -> dict:
        return self.nucleo.cfg["remoto"]

    @property
    def remoto_activo(self) -> bool:
        return bool(self.cfg_remoto.get("activo"))

    def url_local(self, con_token: bool = True) -> str:
        u = f"http://127.0.0.1:{self.puerto}/"
        return u + (f"?local={self.token_local}" if con_token else "")

    def urls_lan(self) -> list[str]:
        if not self.remoto_activo or self.host != "0.0.0.0":
            return []
        return [f"http://{ip}:{self.puerto}/" for ip in ips_locales()]

    def url_lanzador(self) -> str:
        """Página fija (GitHub Pages) para entrar desde el navegador de otro ordenador."""
        propia = str(self.cfg_remoto.get("lanzador") or "").strip()
        if propia:
            return propia if propia.endswith("/") else propia + "/"
        repo = str(self.nucleo.cfg.get("actualizaciones", {}).get("repo") or "alejandrocastrobcn/PilotoPC")
        dueno, _, nombre = repo.partition("/")
        return f"https://{dueno.lower()}.github.io/{nombre}/"

    def origen_lanzador(self) -> str:
        from urllib.parse import urlsplit
        u = urlsplit(self.url_lanzador())
        return f"{u.scheme}://{u.netloc}"

    def presentacion(self, via: str = "wifi") -> dict:
        """Lo que puede saber cualquiera de la WiFi (sin vincular): que aquí hay un PilotoPC.
        Por el túnel (Internet) se dice lo justo: ni el nombre del PC ni el puerto."""
        if via == "tunel":
            return {"app": "PilotoPC", "version": VERSION, "pc": self.pc["id"], "remoto": self.remoto_activo,
                    "protocolo": 2}
        datos = {"app": "PilotoPC", "nombre": socket.gethostname(), "version": VERSION, "puerto": self.puerto,
                 "pc": self.pc["id"], "remoto": self.remoto_activo, "protocolo": 2}
        if APK.is_file():
            try:
                datos["app_android"] = json.loads(APK_VERSION.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return datos

    # -------------------------------------------------------------------- eventos ----
    def _enganchar_nucleo(self):
        n = self.nucleo
        n.registro.suscribir(lambda e: self.emitir({"t": "linea", **e}))
        n.oyentes_estado.append(lambda ocupado: self.emitir({"t": "estado", **n.estado()}))
        n.oyentes_config.append(lambda: self.emitir({"t": "config"}))
        n.oyentes_evento.append(self.emitir)
        self.dispositivos.oyentes.append(lambda: self.emitir({"t": "dispositivos"}))

    def emitir(self, ev: dict, filtro=None):
        """Envía un evento a las pantallas conectadas (a todas, o a las que `filtro(quien)` acepte).
        Se puede llamar desde cualquier hilo."""
        if self.loop is None or self.loop.is_closed():
            return
        try:
            self.loop.call_soon_threadsafe(self._difundir, ev, filtro)
        except RuntimeError:
            pass

    def _difundir(self, ev: dict, filtro=None):
        for c in list(self.clientes):
            if filtro is None or filtro(c.quien):
                c.poner(ev)

    # --------------------------------------------------------------- arrancar/parar ----
    def iniciar(self, espera: float = 10.0) -> int:
        """Arranca en un hilo propio. Devuelve el puerto (lanza el error si no pudo)."""
        if self.hilo and self.hilo.is_alive():
            return self.puerto
        self._listo.clear()
        self.hilo = threading.Thread(target=self._hilo, name="servidor", daemon=True)
        self.hilo.start()
        self._listo.wait(espera)
        if self._error:
            raise self._error
        if not self.puerto:
            raise RuntimeError("El servidor de PilotoPC no arrancó a tiempo.")
        self.tunel.aplicar()
        from .. import extras
        extras.iniciar(self)
        return self.puerto

    def _hilo(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._arrancar())
        except Exception as e:  # noqa: BLE001
            self._error = e
            self._listo.set()
            return
        self._listo.set()
        try:
            self.loop.run_forever()
        finally:
            try:
                self.loop.run_until_complete(self._apagar())
            except Exception:
                pass
            self.loop.close()

    def crear_app(self) -> web.Application:
        from . import rutas
        app = web.Application(middlewares=[self._mw_seguridad, self._mw_auth], client_max_size=16 * 1024 * 1024)
        app["servidor"] = self
        rutas.registrar(app)
        from ..extras import rutas as rutas_extras
        rutas_extras.registrar(app)
        app.router.add_get("/ws", self._ws_eventos)
        try:
            from ..pantalla import Pantalla
            (self.extras.get("pantalla") or Pantalla(self)).registrar(app)
        except Exception as e:  # noqa: BLE001  (p. ej. falta numpy/av: todo lo demás sigue funcionando)
            self.nucleo.log(f"⚠ La pantalla remota no está disponible: {e}", "aviso")
        from ..espejo import Espejo
        (self.extras.get("espejo") or Espejo(self)).registrar(app)
        app.router.add_get("/app.apk", self._apk)
        app.router.add_get("/PilotoPC.apk", self._apk)
        app.router.add_route("*", "/api/{resto:.*}", self._no_existe)
        app.router.add_get("/{ruta:.*}", self._estatico)
        return app

    async def _arrancar(self):
        self.runner = web.AppRunner(self.crear_app(), access_log=None, handle_signals=False)
        await self.runner.setup()
        await self._abrir_sitio()
        if self.remoto_activo:
            self.descubridor.iniciar()

    async def _abrir_sitio(self, preferido: int | None = None):
        host = "0.0.0.0" if self.remoto_activo else "127.0.0.1"
        base = int(self.cfg_remoto.get("puerto", 8765))
        candidatos = [base, *range(base + 1, base + 10)]
        if preferido in candidatos:      # al reconfigurar, conservar el puerto (la ventana lo está usando)
            candidatos.remove(preferido)
            candidatos.insert(0, preferido)
        # En Linux/Mac SO_REUSEADDR solo permite reutilizar un puerto en TIME_WAIT. En Windows
        # permitiría que otro programa «robe» el puerto, y allí no hace falta: se deja apagado.
        reusar = os.name != "nt"
        ultimo_error = None
        for puerto in candidatos:
            sitio = web.TCPSite(self.runner, host, puerto, reuse_address=reusar)
            try:
                await sitio.start()
            except OSError as e:
                ultimo_error = e
                continue
            anterior, self.sitio, self.puerto, self.host = self.puerto, sitio, puerto, host
            if puerto != base and puerto != preferido:
                self.nucleo.log(f"ℹ El puerto {base} estaba ocupado: PilotoPC usa el {puerto}.")
            if anterior and anterior != puerto and self.al_cambiar_puerto:
                self.al_cambiar_puerto(puerto)
            return
        raise OSError(f"No hay ningún puerto libre entre {base} y {base + 9}: {ultimo_error}")

    async def _reabrir(self):
        if self.sitio:
            await self.sitio.stop()      # cierra solo la escucha: las conexiones abiertas siguen vivas
            self.sitio = None
        await self._abrir_sitio(preferido=self.puerto)

    def reconfigurar(self):
        """Tras activar/desactivar el acceso remoto: escuchar solo en este PC o también en la red."""
        if not self.loop:
            return
        quiere = "0.0.0.0" if self.remoto_activo else "127.0.0.1"
        if quiere != self.host or int(self.cfg_remoto.get("puerto", 8765)) != self.puerto:
            fut = asyncio.run_coroutine_threadsafe(self._reabrir(), self.loop)
            try:
                fut.result(10)
            except Exception as e:  # noqa: BLE001
                self.nucleo.log(f"⚠ No pude cambiar el acceso remoto: {e}", "aviso")
        if self.remoto_activo:
            self.descubridor.iniciar()
        else:
            self.descubridor.detener()
            self._cerrar_remotos()
        self.emitir({"t": "sistema"})

    def _cerrar_remotos(self):
        """Al desactivar el acceso remoto, se cortan las conexiones de los dispositivos."""
        if not self.loop:
            return

        async def cerrar():
            for c in list(self.clientes):
                if c.quien.get("tipo") != "local":
                    await c.ws.close(code=4403, message=b"acceso remoto desactivado")
            for f in list(self.extras.get("al_cerrar_remotos", [])):
                try:
                    await f()
                except Exception:  # noqa: BLE001
                    pass
        asyncio.run_coroutine_threadsafe(cerrar(), self.loop)

    async def _apagar(self):
        for c in list(self.clientes):
            try:
                await c.ws.close()
            except Exception:
                pass
        if self.runner:
            await self.runner.cleanup()

    def detener(self):
        from .. import extras
        extras.detener(self)
        self.descubridor.detener()
        self.tunel.detener()
        pantalla = self.extras.get("pantalla")
        if pantalla:
            pantalla.detener()
        if self.loop and self.loop.is_running():
            self.loop.call_soon_threadsafe(self.loop.stop)
        if self.hilo and self.hilo.is_alive() and self.hilo is not threading.current_thread():
            self.hilo.join(5)

    # -------------------------------------------------------------------- ajustes ----
    def cambiar_ajustes(self, datos: dict, local: bool = True) -> tuple[dict, dict]:
        """Valida, guarda y aplica ajustes (desde la interfaz o el icono de la bandeja).
        Devuelve (cambiados, errores). Llamar fuera del bucle del servidor: puede reabrir el puerto."""
        from . import ajustes
        limpios, errores = ajustes.validar(datos, local)
        cfg = self.nucleo.cfg
        cambiados: dict = {}
        with self._cerrojo_ajustes:
            for seccion, campos in limpios.items():
                for clave, v in campos.items():
                    if cfg[seccion].get(clave) != v:
                        cfg[seccion][clave] = v
                        cambiados.setdefault(seccion, {})[clave] = v
            if cambiados:
                self.nucleo.guardar_config()
        if cambiados:
            self._efectos(cambiados)
            for f in list(self.nucleo.oyentes_config):   # la ventana y el móvil se refrescan
                try:
                    f()
                except Exception:  # noqa: BLE001
                    pass
        return cambiados, errores

    def _efectos(self, cambiados: dict):
        """Lo que hay que hacer cuando cambian ciertos ajustes."""
        n = self.nucleo
        g = cambiados.get("general", {})
        if "iniciar_con_windows" in g:
            from ..sistema import inicio_con_windows
            error = inicio_con_windows(bool(g["iniciar_con_windows"]))
            if error:
                n.log(f"⚠ {error}", "aviso")
        r = cambiados.get("remoto", {})
        if "activo" in r or "puerto" in r:
            self.reconfigurar()
            n.log("📱 Acceso desde otros dispositivos " + ("activado." if self.remoto_activo else "desactivado."))
        if "activo" in r:
            self.seguridad.anotar("remoto", "Acceso remoto " + ("encendido" if self.remoto_activo else "apagado"))
        if "tunel" in r or "activo" in r:
            self.tunel.aplicar()
        if "ntfy" in r and self.tunel.fase == "disponible":
            threading.Thread(target=self.tunel._anunciar, kwargs={"forzar": True}, daemon=True).start()
        llm = cambiados.get("llm", {})
        if "motor_integrado" in llm and not llm["motor_integrado"]:
            from .. import motor
            motor.devolver_autoarranque(n.log)
        if set(llm) & {"backend", "url", "modelo", "modelo_texto", "motor_integrado", "api_key"}:
            threading.Thread(target=n.comprobar_modelo, daemon=True).start()
        for f in list(self.extras.get("al_cambiar_ajustes", [])):
            try:
                f(cambiados)
            except Exception:  # noqa: BLE001
                pass

    # ------------------------------------------------------------------- seguridad ----
    def ip_cliente(self, request: web.Request) -> str:
        remota = request.remote or ""
        if remota in LOCALES and request.headers.get("Cf-Connecting-Ip"):
            return request.headers["Cf-Connecting-Ip"][:64]   # viene por el túnel (cloudflared corre aquí)
        return remota

    @staticmethod
    def via(request: web.Request) -> str:
        """«tunel» (Internet), «local» (este PC) o «wifi»."""
        if (request.remote or "") in LOCALES:
            return "tunel" if request.headers.get("Cf-Connecting-Ip") else "local"
        return "wifi"

    def _al_cambiar_ip(self, d: dict, anterior: str, nueva: str):
        if not anterior or nueva in LOCALES:
            return
        self.seguridad.anotar("conexion", f"«{d['nombre']}» se conectó desde otra dirección", ip=nueva,
                              dispositivo=d["id"])

    def quien(self, token: str | None, ip: str = "") -> dict | None:
        """¿De quién es este token? None si no vale."""
        if not token:
            return None
        if secrets.compare_digest(token, self.token_local):
            return {"tipo": "local", "id": "pc", "nombre": "Este PC", "pin_pendiente": False}
        if not self.remoto_activo:
            return None
        d = self.dispositivos.comprobar(token, ip)
        if not d:
            return None
        return {"tipo": d["tipo"], "id": d["id"], "nombre": d["nombre"],
                "pin_pendiente": self.dispositivos.necesita_pin(d)}

    def limite(self, clave: str, maximo: int, segundos: float) -> bool:
        """True si se permite (no más de `maximo` veces en `segundos`)."""
        ahora = time.time()
        marcas = [t for t in self._limites.get(clave, []) if ahora - t < segundos]
        if len(marcas) >= maximo:
            self._limites[clave] = marcas
            return False
        marcas.append(ahora)
        self._limites[clave] = marcas
        return True

    @web.middleware
    async def _mw_seguridad(self, request: web.Request, handler):
        origen = request.headers.get("Origin")
        cors = origen == ORIGEN_APP_ANDROID or (
            bool(origen) and origen == self.origen_lanzador() and request.path in RUTAS_LANZADOR)
        if request.method == "OPTIONS" and cors:
            resp = web.Response(status=204)
        else:
            try:
                resp = await handler(request)
            except web.HTTPException as e:
                self._cabeceras(e.headers, cors, origen)
                raise
        if isinstance(resp, web.WebSocketResponse):
            return resp
        self._cabeceras(resp.headers, cors, origen)
        return resp

    @staticmethod
    def _cabeceras(h, cors: bool, origen: str | None):
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Content-Security-Policy", CSP)
        h.setdefault("Permissions-Policy", "camera=(self), geolocation=(), microphone=(self)")   # cámara: leer QR
        if cors:
            h["Access-Control-Allow-Origin"] = origen
            h["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
            h["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            h["Access-Control-Max-Age"] = "600"
            h["Vary"] = "Origin"

    @web.middleware
    async def _mw_auth(self, request: web.Request, handler):
        ruta = request.path
        if not ruta.startswith("/api/") or ruta in RUTAS_PUBLICAS or request.method == "OPTIONS" \
                or ruta.startswith("/api/archivos/bajar/"):      # la llave va en la dirección (caduca sola)
            return await handler(request)
        cab = request.headers.get("Authorization", "")
        token = cab[7:].strip() if cab.lower().startswith("bearer ") else None
        ip = self.ip_cliente(request)
        if self.seguridad.bloqueada(ip):
            return _json({"error": "Demasiados intentos fallidos desde aquí. Espera unos minutos.",
                          "codigo": "bloqueado"}, 429)
        q = self.quien(token, ip)
        if q is None:
            if token and not self.remoto_activo and token != self.token_local:
                return _json({"error": "El acceso remoto está desactivado en el PC.", "codigo": "remoto_off"}, 403)
            if token:
                self.seguridad.fallo(ip, "llave no válida", self.via(request))
            return _json({"error": "No autorizado. Vuelve a vincular este dispositivo.", "codigo": "auth"}, 401)
        if q["pin_pendiente"] and ruta not in RUTAS_SIN_PIN:
            return _json({"error": "Escribe el PIN de PilotoPC.", "codigo": "pin"}, 401)
        request["quien"] = q
        return await handler(request)

    # -------------------------------------------------------------- rutas base ----
    async def _no_existe(self, request):
        return _json({"error": "no encontrado"}, 404)

    async def _apk(self, request):
        if not APK.is_file():
            return _json({"error": "Este PC no tiene la app de Android"}, 404)
        return web.FileResponse(APK, headers={
            "Content-Type": "application/vnd.android.package-archive",
            "Content-Disposition": 'attachment; filename="PilotoPC.apk"', "Cache-Control": "no-store"})

    async def _estatico(self, request: web.Request):
        ruta = request.match_info.get("ruta") or "index.html"
        if ".." in ruta.replace("\\", "/").split("/") or "\x00" in ruta:
            raise web.HTTPNotFound()
        archivo = (WEB / ruta).resolve()
        base = WEB.resolve()
        if base not in archivo.parents or not archivo.is_file():
            if "." in ruta.rsplit("/", 1)[-1]:
                raise web.HTTPNotFound()
            archivo = base / "index.html"          # rutas de la interfaz (SPA)
        cache = "public, max-age=31536000, immutable" if "/assets/" in f"/{ruta}" else "no-cache"
        return web.FileResponse(archivo, headers={"Cache-Control": cache})

    async def autenticar_ws(self, request: web.Request, ws: web.WebSocketResponse) -> dict | None:
        """Primer mensaje de cada WebSocket: {"t": "auth", "token": …}. Cierra con 4401 si no vale."""
        try:
            msg = await asyncio.wait_for(ws.receive(), 10)
            datos = json.loads(msg.data) if msg.type == WSMsgType.TEXT else {}
        except (asyncio.TimeoutError, ValueError, TypeError):
            datos = {}
        if not isinstance(datos, dict):
            datos = {}
        ip = self.ip_cliente(request)
        token = datos.get("token") if datos.get("t") == "auth" else None
        token = token if isinstance(token, str) else None
        q = None if self.seguridad.bloqueada(ip) else self.quien(token, ip)
        if q is None or q["pin_pendiente"]:
            if q is None and token and self.remoto_activo:
                self.seguridad.fallo(ip, "llave no válida", self.via(request))
            await ws.close(code=4401, message=b"no autorizado")
            return None
        return q

    async def _ws_eventos(self, request: web.Request):
        ws = web.WebSocketResponse(heartbeat=25, max_msg_size=1 << 20)
        await ws.prepare(request)
        q = await self.autenticar_ws(request, ws)
        if q is None:
            return ws
        cliente = _Cliente(ws, q)
        n = self.nucleo
        await ws.send_str(json.dumps({"t": "hola", "quien": q, "version": VERSION, "arranque": self.arranque,
                                      "estado": n.estado(), "registro": n.registro.desde(0)[-400:],
                                      "viendo": self.extras["pantalla"].quienes() if "pantalla" in self.extras else []},
                                     ensure_ascii=False))
        cliente.tarea = asyncio.ensure_future(cliente.escribir())
        self.clientes.add(cliente)
        self.emitir({"t": "conexiones", "n": len(self.clientes)})
        self._avisar_cliente(q, True)
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    d = json.loads(msg.data)
                except ValueError:
                    continue
                if d.get("t") == "ping":
                    cliente.poner({"t": "pong", "ts": d.get("ts")})
        finally:
            self.clientes.discard(cliente)
            if cliente.tarea:
                cliente.tarea.cancel()
            self.emitir({"t": "conexiones", "n": len(self.clientes)})
            self._avisar_cliente(q, False)
        return ws

    def _avisar_cliente(self, quien: dict, entra: bool):
        """Avisa a quien quiera saberlo (extras["al_cliente"]) de que una ventana o la app del móvil se abre o se cierra."""
        for f in list(self.extras.get("al_cliente", [])):
            try:
                f(quien, entra)
            except Exception as e:  # noqa: BLE001 - un oyente roto no tumba la conexión
                self.nucleo.log(f"⚠️ Aviso de conexión: {e}")

    # -------------------------------------------------------------- utilidades ----
    def en_hilo(self, funcion, *args, **kw):
        """Ejecuta algo lento (IA, disco, red) fuera del bucle del servidor."""
        return asyncio.to_thread(funcion, *args, **kw)


def _json(datos, estado: int = 200) -> web.Response:
    return web.json_response(datos, status=estado, dumps=lambda d: json.dumps(d, ensure_ascii=False),
                             headers={"Cache-Control": "no-store"})
