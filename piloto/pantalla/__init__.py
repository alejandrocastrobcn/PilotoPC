"""Pantalla remota: ver el PC desde el móvil (vídeo), manejarlo (ratón/teclado) y oírlo (sonido).

  /ws/pantalla  binario PC→móvil: [tipo u8][n u32][t_ms u32] + datos   (tipo 1 = vídeo clave, 2 = delta,
                3 = JPEG). Texto JSON en los dos sentidos: config, hola, video, cursor, stats, ack, entrada…
  /ws/sonido    binario PC→móvil: [5] + paquete Opus  ó  [6] + PCM 24 kHz mono s16.
Los dos empiezan con {"t":"auth","token":…}, como /ws.
"""
from __future__ import annotations

import asyncio
import json
import secrets
import struct
import threading
import time

from aiohttp import WSMsgType, web

from .captura import Capturas, cursor, monitores
from .codificador import NIVELES, ORDEN_NIVELES, Codificador

MAX_SESIONES = 4
ENTRADA = {"mover", "rel", "boton", "clic", "rueda", "tecla", "tecla_abajo", "tecla_arriba", "texto"}


async def _autenticar(s, request, ws) -> dict | None:
    return await s.autenticar_ws(request, ws)


class Pantalla:
    def __init__(self, servidor):
        from ..control import activar_dpi
        activar_dpi()                      # píxeles reales: la captura y los clics deben usar las mismas medidas
        self.s = servidor
        self.log = servidor.nucleo.log
        self.capturas = Capturas(self.log)
        self._entrada = None
        self._sonido = None
        self.sesiones: set[_Sesion] = set()
        self.oyentes: dict = {}            # WebSocket de sonido → quién escucha
        servidor.extras["pantalla"] = self
        servidor.extras.setdefault("al_revocar", []).append(self._cerrar_de)
        servidor.extras.setdefault("al_cerrar_remotos", []).append(self._cerrar_remotas)

    # ------------------------------------------------------------------ utilidades ----
    @property
    def cfg(self) -> dict:
        return self.s.nucleo.cfg

    @property
    def entrada(self):
        if self._entrada is None:
            from .entrada import Entrada
            self._entrada = Entrada(self.log)
        return self._entrada

    @property
    def sonido(self):
        if self._sonido is None:
            from .sonido import Sonido
            self._sonido = Sonido(self.log)
        return self._sonido

    def puede_ver(self, q: dict) -> bool:
        return q["tipo"] == "local" or bool(self.cfg["remoto"].get("permitir_captura", True))

    def puede_controlar(self, q: dict) -> bool:
        return q["tipo"] == "local" or bool(self.cfg["remoto"].get("permitir_control", True))

    def quienes(self) -> list[str]:
        return sorted({x.quien["nombre"] for x in self.sesiones if x.quien["tipo"] != "local"})

    def _avisar_cambio(self, q: dict, empieza: bool):
        self.s.emitir({"t": "pantalla", "viendo": self.quienes()})
        if q["tipo"] == "local":
            return
        for f in list(self.s.extras.get("al_cambiar_viendo", [])):
            try:
                f(q, empieza)
            except Exception:  # noqa: BLE001
                pass
        if empieza:
            self.log(f"👁 «{q['nombre']}» está viendo la pantalla.")
        else:
            self.log(f"👁 «{q['nombre']}» ha dejado de ver la pantalla.")
        if self.cfg["remoto"].get("aviso_en_pc", True):
            for f in list(self.s.extras.get("al_ver_pantalla", [])):
                try:
                    f(q["nombre"], empieza)
                except Exception:  # noqa: BLE001
                    pass

    async def _cerrar_de(self, id_: str):
        for x in list(self.sesiones):
            if x.quien.get("id") == id_:
                await x.ws.close(code=4401, message=b"desvinculado")
        for ws, q in list(self.oyentes.items()):
            if q.get("id") == id_:
                await ws.close(code=4401, message=b"desvinculado")

    async def _cerrar_remotas(self):
        for x in list(self.sesiones):
            if x.quien["tipo"] != "local":
                await x.ws.close(code=4403, message=b"acceso remoto desactivado")
        for ws, q in list(self.oyentes.items()):
            if q["tipo"] != "local":
                await ws.close(code=4403, message=b"acceso remoto desactivado")

    async def cortar(self):
        """Desde la ventana del PC: echa a todos los que están mirando o escuchando."""
        for x in list(self.sesiones):
            if x.quien["tipo"] != "local":
                await x.ws.close(code=4409, message=b"cortado desde el PC")
        for ws, q in list(self.oyentes.items()):
            if q["tipo"] != "local":
                await ws.close(code=4409, message=b"cortado desde el PC")

    def detener(self):
        self.capturas.detener()
        if self._sonido:
            self._sonido.detener()

    # ------------------------------------------------------------------- rutas ----
    def registrar(self, app: web.Application):
        app.router.add_get("/ws/pantalla", self.ws_pantalla)
        app.router.add_get("/ws/sonido", self.ws_sonido)

    async def ws_pantalla(self, request):
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=1 << 20, compress=False)
        await ws.prepare(request)
        q = await _autenticar(self.s, request, ws)
        if q is None:
            return ws
        if not self.puede_ver(q):
            await ws.close(code=4403, message=b"captura desactivada")
            return ws
        if len(self.sesiones) >= MAX_SESIONES:
            await ws.close(code=4429, message=b"demasiadas sesiones")
            return ws
        try:
            sesion = _Sesion(self, ws, q, asyncio.get_running_loop())
        except Exception as e:  # noqa: BLE001  (sin pantalla: sesión bloqueada, escritorio seguro, sin $DISPLAY…)
            self.s.nucleo.log(f"⚠ No puedo capturar la pantalla: {e}", "aviso")
            await ws.close(code=4500, message=b"no se puede capturar la pantalla")
            return ws
        self.sesiones.add(sesion)
        self._avisar_cambio(q, True)
        try:
            await sesion.atender()
        finally:
            self.sesiones.discard(sesion)
            # cerrar espera al hilo de envío, que a su vez usa este bucle: hacerlo fuera de él
            await asyncio.get_running_loop().run_in_executor(None, sesion.cerrar)
            self._avisar_cambio(q, False)
        return ws

    async def ws_sonido(self, request):
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=1 << 16, compress=False)
        await ws.prepare(request)
        q = await _autenticar(self.s, request, ws)
        if q is None:
            return ws
        if not self.puede_ver(q):
            await ws.close(code=4403, message=b"captura desactivada")
            return ws
        if not self.cfg.get("pantalla", {}).get("sonido", True):
            await ws.close(code=4403, message=b"sonido desactivado")
            return ws
        loop = asyncio.get_running_loop()
        formato = "opus"
        try:
            msg = await asyncio.wait_for(ws.receive(), 10)
            formato = json.loads(msg.data).get("formato", "opus") if msg.type == WSMsgType.TEXT else "opus"
        except (asyncio.TimeoutError, ValueError, TypeError, AttributeError):
            pass
        pendientes = [0]

        def enviar(datos):
            if datos is None:
                texto = json.dumps({"t": "error", "texto": self.sonido.error or "Sin sonido"}, ensure_ascii=False)
                asyncio.run_coroutine_threadsafe(ws.send_str(texto), loop)
                return
            if pendientes[0] > 25 or ws.closed:          # conexión lenta: mejor saltarse sonido que acumular retraso
                return
            pendientes[0] += 1
            fut = asyncio.run_coroutine_threadsafe(ws.send_bytes(datos), loop)
            fut.add_done_callback(lambda _f: pendientes.__setitem__(0, pendientes[0] - 1))

        self.oyentes[ws] = q
        ident = self.sonido.suscribir(formato, enviar)
        try:
            await ws.send_str(json.dumps({"t": "hola", "formato": formato}))
            async for _msg in ws:
                pass
        finally:
            self.sonido.desuscribir(ident)
            self.oyentes.pop(ws, None)
        return ws


class _Sesion:
    """Una pantalla que mira: recibe órdenes por el WebSocket y un hilo le manda el vídeo."""

    def __init__(self, p: Pantalla, ws, quien: dict, loop):
        self.p, self.ws, self.quien, self.loop = p, ws, quien, loop
        self.id = secrets.token_hex(6)
        self.control = p.puede_controlar(quien)
        cfg = p.cfg.get("pantalla", {})
        self.calidad = cfg.get("calidad", "auto")
        self.fps = int(cfg.get("fps", 30))
        self.codecs = ["jpeg"]
        self.monitores = monitores()
        principal = next((m for m in self.monitores if m.get("principal")), self.monitores[0] if self.monitores else None)
        self.mon = principal
        self.nivel = "media" if self.calidad == "auto" else self.calidad
        self.activo = True
        self.pausa = False
        self.grabacion = None                   # macro que se está grabando desde aquí
        self.reconfigurar = True
        self.pedir_clave = True
        self.listo = threading.Event()          # llega la primera config del móvil
        self.acks = threading.Condition()
        self.en_vuelo: dict[int, float] = {}
        self.rtt = 0.0
        self.t0 = time.perf_counter()
        self._bytes = 0
        self._fotos = 0
        self._bloqueado = 0.0
        self._ventana = time.perf_counter()
        self._cambio_nivel = time.perf_counter()
        self._bien_desde = time.perf_counter()
        self.fuente = None
        self.cod: Codificador | None = None
        self.hilo = threading.Thread(target=self._emitir, name="pantalla-envio", daemon=True)

    # --------------------------------------------------------------- recibir ----
    async def atender(self):
        ws = self.ws
        await self._enviar_json({"t": "hola", "monitores": self.monitores, "monitor": self.mon["n"] if self.mon else 1,
                                 "control": self.control, "calidad": self.calidad, "fps": self.fps,
                                 "pc": self.p.s.pc["id"]})
        self.hilo.start()
        tarea_cursor = asyncio.ensure_future(self._cursor())
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    o = json.loads(msg.data)
                except ValueError:
                    continue
                t = o.get("t")
                if t == "ack":
                    self._ack(int(o.get("n", -1)))
                elif t in ENTRADA:
                    if self.control:
                        self.p.entrada.poner(self.id, o, self.mon)
                        if self.grabacion is not None:
                            self.grabacion.anotar(o, self.mon)
                elif t == "grabar":
                    await self._grabar(bool(o.get("si")))
                elif t == "config":
                    self._config(o)
                elif t == "clave":
                    self.pedir_clave = True
                elif t == "pausa":
                    self.pausa = bool(o.get("si"))
                    if not self.pausa:
                        self.pedir_clave = True
                    with self.acks:
                        self.acks.notify_all()
                elif t == "ping":
                    await self._enviar_json({"t": "pong", "ts": o.get("ts")})
        finally:
            tarea_cursor.cancel()

    async def _grabar(self, si: bool):
        """Grabar una macro con lo que se manda desde aquí (dedos, ratón, barra de teclas…)."""
        macros = self.p.s.extras.get("macros")
        if macros is None or not self.control:
            await self._enviar_json({"t": "grabacion", "estado": "error",
                                     "error": "Para grabar macros hace falta poder usar el ratón y el teclado del PC."})
            return
        if si:
            from ..extras.macros import Grabacion
            self.grabacion = Grabacion("remoto", self.quien)
            await self._enviar_json({"t": "grabacion", "estado": "grabando", "donde": "remoto"})
        elif self.grabacion is not None:
            g, self.grabacion = self.grabacion, None
            info = macros.guardar_pendiente(g)
            await self._enviar_json({"t": "grabacion", "estado": "lista", "donde": "remoto", **info})

    def _config(self, o: dict):
        if isinstance(o.get("codecs"), list):
            self.codecs = [c for c in o["codecs"] if c in ("h264", "vp8", "jpeg")] or ["jpeg"]
            pref = self.p.cfg.get("pantalla", {}).get("codec", "auto")
            if pref in self.codecs:                  # Ajustes › Pantalla remota › Formato del vídeo
                self.codecs.remove(pref)
                self.codecs.insert(0, pref)
        if o.get("calidad") in ("auto", *NIVELES):
            self.calidad = o["calidad"]
            self.nivel = "media" if self.calidad == "auto" else self.calidad
        if o.get("fps"):
            self.fps = max(5, min(60, int(o["fps"])))
        if o.get("monitor"):
            m = next((x for x in monitores() if x["n"] == int(o["monitor"])), None)
            if m:
                self.mon = m
        self.reconfigurar = True
        self.listo.set()
        with self.acks:
            self.acks.notify_all()

    def _ack(self, n: int):
        with self.acks:
            t = self.en_vuelo.pop(n, None)
            if t is not None:
                rtt = time.perf_counter() - t
                self.rtt = rtt if not self.rtt else self.rtt * 0.8 + rtt * 0.2
            self.acks.notify_all()

    # ---------------------------------------------------------------- enviar ----
    async def _enviar_json(self, d: dict):
        if not self.ws.closed:
            await self.ws.send_str(json.dumps(d, ensure_ascii=False))

    def _json_desde_hilo(self, d: dict):
        asyncio.run_coroutine_threadsafe(self._enviar_json(d), self.loop).result(10)

    def _binario_desde_hilo(self, datos: bytes):
        asyncio.run_coroutine_threadsafe(self.ws.send_bytes(datos), self.loop).result(10)

    async def _cursor(self):
        ultimo = None
        while not self.ws.closed:
            await asyncio.sleep(1 / 30)
            m = self.mon
            if not m:
                continue
            try:
                x, y, visible, forma = cursor()
            except Exception:  # noqa: BLE001
                continue
            dentro = m["x"] <= x < m["x"] + m["ancho"] and m["y"] <= y < m["y"] + m["alto"]
            d = {"t": "cursor", "x": round((x - m["x"]) / max(1, m["ancho"] - 1), 5),
                 "y": round((y - m["y"]) / max(1, m["alto"] - 1), 5), "v": bool(visible and dentro), "f": forma}
            if d != ultimo:
                ultimo = d
                try:
                    await self._enviar_json(d)
                except (ConnectionResetError, RuntimeError):
                    return

    def _preparar(self):
        """(Re)abre la captura y el codificador según lo que pide el móvil."""
        if self.mon is None:
            raise RuntimeError("No se encuentra ninguna pantalla en este PC.")
        if self.fuente is None or self.fuente.mon["n"] != self.mon["n"]:
            if self.fuente is not None:
                self.p.capturas.soltar(self.fuente)
            self.fuente = self.p.capturas.tomar(self.mon, self.fps)
        self.fuente.fps = max(self.fuente.fps, self.fps)
        cod, ultimo_error = None, None
        for tipo in self.codecs:
            try:
                cod = Codificador(tipo, self.mon["ancho"], self.mon["alto"], self.nivel, self.fps)
                break
            except Exception as e:  # noqa: BLE001
                ultimo_error = e
        if cod is None:
            raise RuntimeError(f"No se pudo preparar el vídeo: {ultimo_error}")
        self.cod = cod
        with self.acks:
            self.en_vuelo.clear()
        self.pedir_clave = True
        self.reconfigurar = False
        self._json_desde_hilo({"t": "video", "codec": cod.codec, "tipo": cod.tipo, "ancho": cod.w, "alto": cod.h,
                               "monitor": self.mon["n"], "mon_ancho": self.mon["ancho"], "mon_alto": self.mon["alto"],
                               "nivel": self.nivel, "calidad": self.calidad, "motor": cod.descripcion})

    def _emitir(self):
        self.listo.wait(5)                 # si el móvil no manda config, se empieza igual (JPEG)
        vista, n, ultimo_envio = -1, 0, 0.0
        max_vuelo = 3
        try:
            while self.activo and not self.ws.closed:
                if self.reconfigurar:
                    self._preparar()
                    vista = -1
                    max_vuelo = 2 if self.cod.tipo == "jpeg" else 3
                # 1) no mandar más si el móvil va atrasado (o está en pausa)
                while True:
                    t_espera = time.perf_counter()
                    with self.acks:
                        if not (self.activo and not self.reconfigurar
                                and (self.pausa or len(self.en_vuelo) >= max_vuelo)):
                            break
                        if not self.pausa and self.en_vuelo and \
                                time.perf_counter() - min(self.en_vuelo.values()) > 5:
                            self.en_vuelo.clear()          # se perdió algún ack: no quedarse colgado
                            self.pedir_clave = True
                            break
                        self.acks.wait(0.25)
                    if not self.pausa:
                        self._bloqueado += time.perf_counter() - t_espera
                    self._medir()                          # fuera del cerrojo (usa el bucle del servidor)
                if not self.activo or self.reconfigurar:
                    continue
                # 2) ritmo: como mucho `fps` imágenes por segundo
                hueco = ultimo_envio + 1 / self.fps - time.perf_counter()
                if hueco > 0:
                    time.sleep(hueco)
                # 3) esperar a que cambie algo (o mandar ya si hace falta un fotograma clave)
                version, img = self.fuente.esperar(vista, 0.05 if self.pedir_clave else 0.5)
                self._medir()
                if img is None or (version == vista and not self.pedir_clave):
                    if self.fuente.error and img is None:
                        self._json_desde_hilo({"t": "aviso", "texto": f"No puedo capturar la pantalla: {self.fuente.error}"})
                        time.sleep(1)
                    continue
                clave = self.pedir_clave
                self.pedir_clave = False
                ms = int((time.perf_counter() - self.t0) * 1000) & 0xFFFFFFFF
                for datos, es_clave in self.cod.codificar(img, clave, ms):
                    n = (n + 1) & 0xFFFFFFFF
                    tipo = 3 if self.cod.tipo == "jpeg" else (1 if es_clave else 2)
                    with self.acks:
                        self.en_vuelo[n] = time.perf_counter()
                    self._binario_desde_hilo(struct.pack(">BII", tipo, n, ms) + datos)
                    self._bytes += len(datos) + 9
                    self._fotos += 1
                vista = version
                ultimo_envio = time.perf_counter()
        except Exception as e:  # noqa: BLE001
            if self.activo and not self.ws.closed:
                self.p.log(f"⚠ Pantalla remota: {e}", "aviso")
                try:
                    self._json_desde_hilo({"t": "error", "texto": str(e)[:300]})
                except Exception:  # noqa: BLE001
                    pass
                asyncio.run_coroutine_threadsafe(self.ws.close(code=4500, message=b"error"), self.loop)

    def _medir(self):
        """Cada segundo: estadísticas para el móvil y, en «auto», subir o bajar la calidad."""
        ahora = time.perf_counter()
        dt = ahora - self._ventana
        if dt < 1:
            return
        bloqueado = self._bloqueado / dt
        stats = {"t": "stats", "fps": round(self._fotos / dt, 1), "kbps": round(self._bytes * 8 / dt / 1000),
                 "rtt": round(self.rtt * 1000), "nivel": self.nivel, "atasco": round(bloqueado, 2)}
        self._ventana, self._bytes, self._fotos, self._bloqueado = ahora, 0, 0, 0.0
        try:
            self._json_desde_hilo(stats)
        except Exception:  # noqa: BLE001
            return
        if self.calidad != "auto" or self.cod is None:
            return
        i = ORDEN_NIVELES.index(self.nivel)
        mal = bloqueado > 0.35 or self.rtt > 0.45
        if not mal and (bloqueado > 0.08 or self.rtt > 0.15):
            self._bien_desde = ahora
        if mal:
            self._bien_desde = ahora
            if i > 0 and ahora - self._cambio_nivel > 3:
                self.nivel = ORDEN_NIVELES[i - 1]
                self._cambio_nivel = ahora
                self.reconfigurar = True
        elif i < len(ORDEN_NIVELES) - 1 and ahora - self._bien_desde > 8 and ahora - self._cambio_nivel > 8:
            self.nivel = ORDEN_NIVELES[i + 1]
            self._cambio_nivel = ahora
            self._bien_desde = ahora
            self.reconfigurar = True

    def cerrar(self):
        self.activo = False
        with self.acks:
            self.acks.notify_all()
        self.listo.set()
        if self.p._entrada is not None:
            self.p._entrada.soltar(self.id)
        if self.hilo.is_alive():
            self.hilo.join(2)
        if self.fuente is not None:
            self.p.capturas.soltar(self.fuente)
            self.fuente = None
        if self.cod is not None:
            self.cod.cerrar()
