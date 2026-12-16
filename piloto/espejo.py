"""Manejar el móvil desde el PC: ver la pantalla del teléfono en directo y tocarla con el ratón y el teclado.

El móvil (app 2.2+) es quien comparte: cuando su dueño acepta «compartir la pantalla» (Android lo pregunta cada
vez), la app abre /ws/movil/espejo y se queda esperando. El PC (su ventana, o un navegador vinculado) abre
/ws/espejo?movil=ID y desde ese momento el PC hace de puente:

  móvil → PC → ventana   texto JSON (video, stats, aviso, estado) y binario [tipo u8][n u32][t_ms u32] + datos
                         (tipo 1 = H.264 clave, 2 = H.264 delta, 3 = JPEG; igual que /ws/pantalla)
  ventana → PC → móvil   config, clave, pausa, ack y lo que se hace con el ratón y el teclado (toque, rueda, zoom,
                         texto, tecla, boton…)

Así la ventana usa el mismo visor que la pantalla remota (lib/pantalla/visor.ts). Los acuses («ack») los manda
la ventana y le llegan al móvil: el móvil nunca manda más imágenes de las que el PC puede pintar.

Cuando nadie mira, el móvil deja de capturar (no gasta batería) pero sigue conectado: al volver a abrir la vista
se ve al momento. Si el móvil se corta (cambio de red…), la ventana sigue abierta esperando a que vuelva.

Si la app del móvil está cerrada, «Pedir al móvil» le manda un aviso (el mismo camino cifrado de los avisos) para
que su dueño lo acepte con un toque.
"""
from __future__ import annotations

import asyncio
import json
import secrets
import socket
import threading
import time

from aiohttp import WSMsgType, web

# Lo que la ventana puede mandar al móvil
DEL_VISOR = {"config", "clave", "pausa", "ack", "ping", "toque", "rueda", "zoom", "texto", "tecla", "boton",
             "accesibilidad"}
# Lo que el móvil puede mandar a la ventana
DEL_MOVIL = {"video", "stats", "aviso", "error", "pong", "foco"}
ESPERA_PEDIR = 4.0                 # s entre dos peticiones al mismo móvil
PEDIDO_VIGENTE = 180.0             # s: si la app del móvil se abre en este rato y el PC sigue esperando, se le repite


class _Movil:
    """Un móvil que está compartiendo su pantalla."""

    def __init__(self, ws: web.WebSocketResponse, quien: dict, info: dict):
        self.ws = ws
        self.quien = quien
        self.info = info
        self.video: dict | None = None         # el último «video» (para quien abra la vista a mitad)
        self.desde = time.time()


class _Visor:
    """Una ventana mirando un móvil."""

    def __init__(self, ws: web.WebSocketResponse, quien: dict, movil: str):
        self.ws = ws
        self.quien = quien
        self.movil = movil
        self.config: dict | None = None
        self.pausa = False


class Espejo:
    def __init__(self, servidor):
        self.s = servidor
        self.log = servidor.nucleo.log
        self.moviles: dict[str, _Movil] = {}
        self.visores: dict[str, _Visor] = {}
        self._pedido: dict[str, float] = {}
        servidor.extras["espejo"] = self
        servidor.extras.setdefault("al_revocar", []).append(self._cerrar_de)
        servidor.extras.setdefault("al_cerrar_remotos", []).append(self._cerrar_remotos)
        servidor.extras.setdefault("al_cliente", []).append(self._al_cliente)

    def registrar(self, app: web.Application):
        app.router.add_get("/ws/movil/espejo", self.ws_movil)
        app.router.add_get("/ws/espejo", self.ws_visor)

    # ---------------------------------------------------------------------- estado ----
    def lista(self) -> list[dict]:
        """Los móviles vinculados y qué se puede hacer con cada uno (para la vista «Móvil»)."""
        abiertos = {c.quien.get("id") for c in self.s.clientes if c.quien.get("tipo") == "movil"}
        hay_aviso = self._aviso_posible()
        res = []
        for d in self.s.dispositivos.lista():
            if d.get("tipo") != "movil":
                continue
            m = self.moviles.get(d["id"])
            info = m.info if m else {}
            res.append({
                "id": d["id"], "nombre": d.get("nombre") or "Móvil", "modelo": d.get("modelo") or info.get("modelo"),
                "compartiendo": m is not None, "viendo": d["id"] in self.visores,
                "toques": bool(info.get("toques")), "android": info.get("android"), "app": info.get("app"),
                "ancho": info.get("ancho"), "alto": info.get("alto"),
                "abierta": d["id"] in abiertos, "aviso": hay_aviso, "ultimo_uso": d.get("ultimo_uso"),
            })
        res.sort(key=lambda x: (not x["compartiendo"], not x["abierta"], -(x["ultimo_uso"] or 0)))
        return res

    def _aviso_posible(self) -> bool:
        avisos = self.s.extras.get("avisos")
        return bool(self.s.remoto_activo and avisos is not None and avisos.cfg.get("activo", True)
                    and getattr(self.s, "cita", None) is not None)

    def _cambio(self):
        self.s.emitir({"t": "espejo", "moviles": self.lista()}, lambda q: q.get("tipo") != "movil")

    def _nombre(self, id_: str) -> str:
        d = self.s.dispositivos.buscar(id_)
        return (d or {}).get("nombre") or "el móvil"

    # ------------------------------------------------------------------ peticiones ----
    def pedir(self, movil: str, quien: dict) -> dict:
        """Pedir al móvil que comparta su pantalla: a la app si está abierta y, si no, con un aviso."""
        d = self.s.dispositivos.buscar(movil)
        if not d or d.get("tipo") != "movil":
            return {"ok": False, "error": "Ese móvil no está vinculado a este PC."}
        if movil in self.moviles:
            return {"ok": True, "ya": True}
        ahora = time.time()
        if ahora - self._pedido.get(movil, 0) < ESPERA_PEDIR:
            return {"ok": True, "repetido": True}
        self._pedido[movil] = ahora
        de = self._quien_pide(quien)
        abiertos = [c for c in self.s.clientes if c.quien.get("id") == movil]
        self.s.emitir({"t": "espejo_pedido", "de": de, "pc": self.s.pc["id"]}, lambda q: q.get("id") == movil)
        aviso = False
        if self._aviso_posible():
            aviso = True
            threading.Thread(target=self._avisar, args=(movil, d.get("nombre") or "tu móvil"), daemon=True).start()
        self.log(f"📱 Pidiendo a «{d.get('nombre')}» que comparta su pantalla con el PC.")
        return {"ok": True, "abierta": bool(abiertos), "aviso": aviso}

    @staticmethod
    def _quien_pide(quien: dict) -> str:
        return socket.gethostname() if quien.get("tipo") == "local" else quien.get("nombre") or "Un navegador"

    def _al_cliente(self, quien: dict, entra: bool):
        """La app de un móvil se abre o se cierra: la lista del PC lo enseña al momento y, si el PC le está esperando
        (el aviso no llegó o no se tocó), la app vuelve a preguntar nada más abrirse."""
        if quien.get("tipo") != "movil":
            return
        self._cambio()
        id_ = quien.get("id")
        v = self.visores.get(id_)
        if (entra and v is not None and id_ not in self.moviles
                and time.time() - self._pedido.get(id_, 0) < PEDIDO_VIGENTE):
            self.s.emitir({"t": "espejo_pedido", "de": self._quien_pide(v.quien), "pc": self.s.pc["id"]},
                          lambda q: q.get("id") == id_)

    def _avisar(self, movil: str, nombre: str):
        """Un aviso solo para ese móvil (los demás lo ignoran: va con «para»)."""
        avisos = self.s.extras.get("avisos")
        if avisos is None:
            return
        a = {"id": secrets.token_hex(5), "ts": round(time.time(), 1), "tipo": "espejo", "nivel": "info",
             "titulo": f"«{socket.gethostname()}» quiere manejar tu móvil",
             "texto": f"Toca aquí para dejar que vea y maneje «{nombre}». Puedes cortarlo cuando quieras.",
             "para": movil}
        try:
            from .cita import cifrar, publicar
            from .extras.avisos import tema_avisos
            cita = self.s.cita
            tema = tema_avisos(cita.tema)
            carga = {"v": 2, "pc": self.s.pc["id"], **a}
            publicar(cita.servidor, tema, cifrar(cita.clave, tema, carga), espera=15)
        except Exception as e:  # noqa: BLE001
            self.log(f"⚠ No pude avisar al móvil: {e}", "aviso")

    async def parar(self, movil: str) -> bool:
        """«Dejar de compartir» desde el PC: el móvil corta la captura."""
        m = self.moviles.get(movil)
        if m is None:
            return False
        await self._a_movil(m, {"t": "parar"})
        return True

    # ------------------------------------------------------------------- el móvil ----
    async def ws_movil(self, request):
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=8 << 20, compress=False)
        await ws.prepare(request)
        q = await self.s.autenticar_ws(request, ws)
        if q is None:
            return ws
        if q["tipo"] != "movil":
            await ws.close(code=4403, message=b"solo la app del movil")
            return ws
        try:
            msg = await asyncio.wait_for(ws.receive(), 15)
            info = json.loads(msg.data) if msg.type == WSMsgType.TEXT else {}
        except (asyncio.TimeoutError, ValueError, TypeError):
            info = {}
        if not isinstance(info, dict) or info.get("t") != "hola":
            await ws.close(code=4400, message=b"falta hola")
            return ws
        info = _limpiar_info(info)
        id_ = q["id"]
        anterior = self.moviles.get(id_)
        m = _Movil(ws, q, info)
        self.moviles[id_] = m
        if anterior is not None:            # se reconectó (o se abrió dos veces): el nuevo manda
            await anterior.ws.close(code=4409, message=b"sustituido")
        await ws.send_str(json.dumps({"t": "hola", "pc": socket.gethostname()}, ensure_ascii=False))
        if anterior is None:
            self.log(f"📱 «{q['nombre']}» comparte su pantalla con el PC.")
        v = self.visores.get(id_)
        if v is not None:
            await self._a_visor(v, {"t": "movil", "conectado": True, "info": info, "control": info["toques"]})
            if v.config is not None:
                await self._a_movil(m, {"t": "ver", "si": not v.pausa, **v.config})
        self._cambio()
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    v = self.visores.get(id_)
                    if v is not None and not v.ws.closed:
                        try:
                            await v.ws.send_bytes(msg.data)
                        except (ConnectionResetError, RuntimeError):
                            pass
                    continue
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    o = json.loads(msg.data)
                except ValueError:
                    continue
                if not isinstance(o, dict):
                    continue
                t = o.get("t")
                if t == "estado":
                    m.info.update(_limpiar_info({**m.info, **o}))
                    v = self.visores.get(id_)
                    if v is not None:
                        await self._a_visor(v, {"t": "movil", "conectado": True, "info": m.info,
                                                "control": m.info["toques"]})
                    self._cambio()
                elif t == "ping":
                    await ws.send_str(json.dumps({"t": "pong", "ts": o.get("ts")}))
                elif t in DEL_MOVIL:
                    if t == "video":
                        m.video = o
                    v = self.visores.get(id_)
                    if v is not None:
                        await self._a_visor(v, o)
        finally:
            if self.moviles.get(id_) is m:
                del self.moviles[id_]
                self.log(f"📱 «{q['nombre']}» ha dejado de compartir su pantalla.")
                v = self.visores.get(id_)
                if v is not None:
                    await self._a_visor(v, {"t": "movil", "conectado": False})
                self._cambio()
        return ws

    # ----------------------------------------------------------------- la ventana ----
    async def ws_visor(self, request):
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=1 << 20, compress=False)
        await ws.prepare(request)
        q = await self.s.autenticar_ws(request, ws)
        if q is None:
            return ws
        if q["tipo"] == "movil":
            await ws.close(code=4403, message=b"desde el PC")
            return ws
        id_ = request.query.get("movil", "")
        d = self.s.dispositivos.buscar(id_)
        if not d or d.get("tipo") != "movil":
            await ws.close(code=4404, message=b"movil no vinculado")
            return ws
        anterior = self.visores.get(id_)
        v = _Visor(ws, q, id_)
        self.visores[id_] = v
        if anterior is not None:
            await anterior.ws.close(code=4409, message=b"abierto en otra ventana")
        m = self.moviles.get(id_)
        await self._a_visor(v, {"t": "hola", "movil": {"id": id_, "nombre": d.get("nombre")},
                                "conectado": m is not None, "info": m.info if m else None,
                                "control": bool(m and m.info.get("toques")),
                                "monitores": [], "monitor": 1, "calidad": "auto", "fps": 30})
        self._cambio()
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    o = json.loads(msg.data)
                except ValueError:
                    continue
                if not isinstance(o, dict) or o.get("t") not in DEL_VISOR:
                    continue
                t = o["t"]
                m = self.moviles.get(id_)
                if t == "ping":
                    await self._a_visor(v, {"t": "pong", "ts": o.get("ts")})
                    continue
                if t == "config":
                    primera = v.config is None
                    v.config = {**(v.config or {}), **{k: o[k] for k in ("codecs", "calidad", "fps") if k in o}}
                    if m is not None:
                        await self._a_movil(m, {"t": "ver", "si": not v.pausa, **v.config} if primera else o)
                    continue
                if t == "pausa":
                    v.pausa = bool(o.get("si"))
                if m is not None:
                    await self._a_movil(m, o)
        finally:
            if self.visores.get(id_) is v:
                del self.visores[id_]
                m = self.moviles.get(id_)
                if m is not None:
                    await self._a_movil(m, {"t": "ver", "si": False})
                self._cambio()
        return ws

    # ---------------------------------------------------------------- utilidades ----
    @staticmethod
    async def _enviar(ws, d: dict):
        if ws.closed:
            return
        try:
            await ws.send_str(json.dumps(d, ensure_ascii=False))
        except (ConnectionResetError, RuntimeError):
            pass

    async def _a_movil(self, m: _Movil, d: dict):
        await self._enviar(m.ws, d)

    async def _a_visor(self, v: _Visor, d: dict):
        await self._enviar(v.ws, d)

    async def _cerrar_de(self, id_: str):
        """Al desvincular un dispositivo: si era un móvil compartiendo, se corta; si miraba, también."""
        m = self.moviles.get(id_)
        if m is not None:
            await m.ws.close(code=4401, message=b"desvinculado")
        for v in list(self.visores.values()):
            if v.quien.get("id") == id_ or v.movil == id_:
                await v.ws.close(code=4401, message=b"desvinculado")

    async def _cerrar_remotos(self):
        for m in list(self.moviles.values()):
            await m.ws.close(code=4403, message=b"acceso remoto desactivado")
        for v in list(self.visores.values()):
            if v.quien.get("tipo") != "local":
                await v.ws.close(code=4403, message=b"acceso remoto desactivado")


def _limpiar_info(o: dict) -> dict:
    """Lo que cuenta el móvil de sí mismo (con límites: viene de fuera)."""
    def entero(k, maximo=100000):
        try:
            return max(0, min(maximo, int(o.get(k) or 0)))
        except (TypeError, ValueError):
            return 0
    return {"ancho": entero("ancho"), "alto": entero("alto"), "densidad": entero("densidad", 2000),
            "modelo": str(o.get("modelo") or "")[:60], "android": str(o.get("android") or "")[:12],
            "app": str(o.get("app") or "")[:20], "toques": bool(o.get("toques")),
            "codecs": [c for c in (o.get("codecs") or []) if c in ("h264", "jpeg")][:2] or ["jpeg"],
            "bloqueado": bool(o.get("bloqueado"))}
