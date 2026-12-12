"""Modo Jugador de Minecraft: el bot entra a un servidor y juega solo a Bedwars, partida tras partida.

PilotoPC arranca `minecraft_bot/pro/jugador.js` con su configuración y habla con él por HTTP en 127.0.0.1:
lee su estado y sus eventos y los reenvía a las pantallas (eventos «jugador» y «jugador_evento»), así que
se ve y se maneja igual desde el PC que desde el móvil. Lo importante (victoria o derrota, ban, código de
Microsoft, que se ha parado) llega además como aviso al móvil.

Aprende de cada partida lo más útil para empezar: lleva la cuenta de victorias de cada estilo por servidor y
modalidad, y en el estilo «adaptativo» elige el de la partida siguiente por muestreo de Thompson (juega más
con el que más gana, sin dejar de probar los otros de vez en cuando).
"""
from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

import requests
from aiohttp import web

from ..config import CARPETA_BOT, CARPETA_DATOS, CARPETA_REGISTROS
from ..util import RUTAS_NODE, RUTAS_NPM, buscar_programa

SERVIDORES = ("propio", "hypixel", "universocraft")
MODALIDADES = ("solo", "dobles", "trios", "cuartetos")
ESTILOS = ("agresivo", "equilibrado", "defensivo")
PUENTES = ("auto", "god", "rapido", "seguro")
NOMBRES_SERVIDOR = {"propio": "Servidor propio", "hypixel": "Hypixel", "universocraft": "Universocraft"}
# lo que tiene que haber en node_modules para el modo Jugador (si falta algo, npm install)
MODULOS = ("mineflayer", "mineflayer-pathfinder", "vec3", "prismarine-chunk")
# eventos del bot que no se enseñan ni se guardan tal cual
PRIVADOS = {"clave_nueva"}
FASES = ("apagado", "instalando", "arrancando", "conectando", "jugando", "parando", "error")


def _estadisticas_vacias() -> dict:
    return {"partidas": 0, "victorias": 0, "derrotas": 0, "kills": 0, "finales": 0, "camas": 0, "muertes": 0}


class Jugador:
    def __init__(self, servidor, archivo: Path | None = None):
        self.s = servidor
        self.archivo = Path(archivo or CARPETA_DATOS / "jugador.json")
        self.proceso: subprocess.Popen | None = None
        self.http = requests.Session()
        self.http.trust_env = False
        self._lock = threading.RLock()
        self._parar = threading.Event()
        self._hilo: threading.Thread | None = None
        self.fase = "apagado"
        self.error: str | None = None
        self.codigo_ms: dict | None = None
        self.inicio: float | None = None
        self.bot: dict = {}                     # último /estado del bot
        self.eventos: deque[dict] = deque(maxlen=300)
        self.salida: deque[str] = deque(maxlen=200)
        self.ultimo_id = 0
        self.estilo_partida: str | None = None
        self.parada_pedida = False
        self._ultimo_push_resultado = 0.0
        self.datos = {"claves": {}, "total": _estadisticas_vacias(), "estilos": {}, "ultimas": []}
        try:
            d = json.loads(self.archivo.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                self.datos.update({k: v for k, v in d.items() if k in self.datos})
        except (OSError, ValueError):
            pass
        servidor.extras["jugador"] = self

    # ------------------------------------------------------------------- ajustes ----
    @property
    def cfg(self) -> dict:
        return self.s.nucleo.cfg["jugador"]

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{int(self.cfg.get('puerto_puente', 3002))}"

    @property
    def activo(self) -> bool:
        return self.fase not in ("apagado", "error")

    def _clave_servidor(self) -> str:
        c = self.cfg
        donde = c.get("servidor") if c.get("servidor") != "propio" else f"{c.get('host')}:{c.get('puerto')}"
        return f"{donde}|{str(c.get('usuario') or '').lower()}"

    def _clave_estilos(self) -> str:
        c = self.cfg
        return f"{c.get('servidor')}|{c.get('juego', 'bedwars')}|{c.get('modalidad', 'solo')}"

    def _guardar(self):
        try:
            self.archivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.archivo.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.datos, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.archivo)
        except OSError:
            pass

    # -------------------------------------------------------------------- estado ----
    def resumen(self) -> dict:
        b = self.bot or {}
        partida = b.get("partida") or {}
        cerebro = b.get("cerebro") or {}
        return {
            "fase": self.fase, "error": self.error, "activo": self.activo, "inicio": self.inicio,
            "codigo_ms": self.codigo_ms, "estilo_partida": self.estilo_partida,
            "servidor": NOMBRES_SERVIDOR.get(self.cfg.get("servidor"), "Servidor"),
            "bot": {
                "conectado": bool(b.get("conectado")), "accion": b.get("accion"), "pausado": bool(b.get("pausado")),
                "parar_tras_partida": bool(b.get("pararTrasPartida")), "partidas": b.get("partidasJugadas", 0),
                "usuario": b.get("usuario"), "version": b.get("version"), "salud": b.get("salud"), "comida": b.get("comida"),
                "en_mano": b.get("en_mano"), "inventario": b.get("inventario") or {}, "cerca": b.get("cerca") or [],
                "estilo": cerebro.get("estilo") or b.get("estilo_partida") or b.get("estilo"),
                "tarea": cerebro.get("tarea"), "cama_viva": partida.get("cama_viva"),
                "equipo": (partida.get("equipo") or {}).get("color") if isinstance(partida.get("equipo"), dict) else partida.get("equipo"),
                "fase_juego": partida.get("fase"), "juego": partida.get("juego"), "segundos": partida.get("segundos"),
                "vivos": partida.get("jugadores_vivos"),
                "stats": partida.get("stats") or {},
            } if b else None,
            "stats": self.datos["total"],
            "estilos": self.datos["estilos"].get(self._clave_estilos(), {}),
            "ultimas": self.datos["ultimas"][-10:],
        }

    def _emitir_estado(self):
        self.s.emitir({"t": "jugador", **self.resumen()})

    def _poner_fase(self, fase: str, error: str | None = None):
        self.fase = fase
        self.error = error
        self._emitir_estado()

    def _aviso(self, titulo: str, texto: str = "", nivel: str = "info", push: bool = True):
        a = self.s.extras.get("avisos")
        if a:
            a.nuevo("minecraft", titulo, texto, nivel=nivel, push=push)

    # ------------------------------------------------------------------ arrancar ----
    def empezar(self) -> None:
        """Arranca el bot en segundo plano (puede tardar: la primera vez instala lo que falta con npm)."""
        with self._lock:
            if self.activo:
                raise RuntimeError("El bot ya está en marcha.")
            self._parar.clear()
            self.parada_pedida = False
            self.codigo_ms = None
            self.bot = {}
            self.eventos.clear()
            self.ultimo_id = 0
            self._poner_fase("arrancando")
        threading.Thread(target=self._arrancar, name="jugador-arranque", daemon=True).start()

    def _arrancar(self):
        try:
            node = buscar_programa("node", RUTAS_NODE)
            if not node:
                raise RuntimeError("No encuentro Node.js. Ejecuta INSTALAR.bat o instálalo desde https://nodejs.org (LTS).")
            self._instalar_modulos()
            if self._parar.is_set():
                return self._poner_fase("apagado")
            self._cerrar_huerfano()
            entorno = dict(os.environ)
            entorno["PILOTO_BOT_CONFIG"] = json.dumps(self._config_bot())
            entorno["PILOTO_PADRE"] = str(os.getpid())     # si PilotoPC desaparece, el bot sale solo
            flags = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0
            self.proceso = subprocess.Popen(
                [node, str(Path("pro") / "jugador.js")], cwd=CARPETA_BOT, env=entorno, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=flags)
            threading.Thread(target=self._leer_salida, args=(self.proceso,), name="jugador-salida", daemon=True).start()
            for _ in range(60):
                if self._vivo():
                    break
                if self.proceso.poll() is not None:
                    raise RuntimeError("El bot se cerró al arrancar: " + " · ".join(list(self.salida)[-3:]))
                time.sleep(0.25)
            else:
                raise RuntimeError("El bot no responde al arrancar.")
            self.inicio = time.time()
            self._poner_fase("conectando")
            self.s.nucleo.log(f"⛏ Modo Jugador: entrando a {NOMBRES_SERVIDOR.get(self.cfg.get('servidor'))} como "
                              f"{self.cfg.get('usuario')}…")
            self._hilo = threading.Thread(target=self._vigilar, name="jugador", daemon=True)
            self._hilo.start()
        except Exception as e:  # noqa: BLE001
            self._matar()
            self._poner_fase("error", str(e))
            self.s.nucleo.log(f"⚠ Modo Jugador: {e}", "aviso")

    def _instalar_modulos(self):
        nm = CARPETA_BOT / "node_modules"
        if all((nm / m / "package.json").exists() for m in MODULOS):
            return
        npm = buscar_programa("npm", RUTAS_NPM) or buscar_programa("npm.cmd")
        if not npm:
            raise RuntimeError("No encuentro npm (viene con Node.js).")
        self._poner_fase("instalando")
        self.s.nucleo.log("📦 Instalando lo que necesita el bot de Minecraft (npm install, solo esta vez)…")
        r = subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=CARPETA_BOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           creationflags=subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0)
        if r.returncode != 0:
            raise RuntimeError("Falló npm install: " + (r.stderr or r.stdout or "")[-400:])
        self._poner_fase("arrancando")

    def _config_bot(self) -> dict:
        c = self.cfg
        servidor = c.get("servidor") if c.get("servidor") in SERVIDORES else "propio"
        cb = {
            "servidor": servidor, "usuario": (c.get("usuario") or "PilotoBot").strip()[:16],
            "juego": "bedwars", "modalidad": c.get("modalidad") if c.get("modalidad") in MODALIDADES else "solo",
            "estilo": c.get("estilo") if c.get("estilo") in (*ESTILOS, "adaptativo") else "adaptativo",
            "partidas": int(c.get("partidas") or 0), "dueno": (c.get("dueno") or "").strip(), "party": bool(c.get("party")),
            "puerto_puente": int(c.get("puerto_puente", 3002)), "chat": "no",
            "carpeta_datos": str(CARPETA_DATOS / "jugador"), "carpeta_auth": str(CARPETA_DATOS / "jugador_cuentas"),
        }
        if c.get("puente") in PUENTES[1:]:
            cb["puente"] = c["puente"]
        if servidor == "propio":
            cb.update(host=(c.get("host") or "localhost").strip(), puerto=int(c.get("puerto") or 25565),
                      version=(c.get("version") or "auto").strip())
        # Hypixel solo deja entrar con cuenta de Microsoft (premium)
        cb["auth"] = "microsoft" if servidor == "hypixel" else (c.get("auth") if c.get("auth") in ("offline", "microsoft") else "offline")
        if cb["estilo"] == "adaptativo":
            self.estilo_partida = self.elegir_estilo()
            cb["estilo_partida"] = self.estilo_partida
        else:
            self.estilo_partida = None
        clave = self.datos["claves"].get(self._clave_servidor())
        if clave:
            cb["clave"] = clave
        return cb

    def _cerrar_huerfano(self):
        """Si quedó un bot de una vez anterior (PilotoPC se cerró de golpe), se le pide que salga."""
        if not self._vivo():
            return
        try:
            self.http.post(self.base + "/salir", timeout=3)
        except requests.RequestException:
            pass
        for _ in range(20):
            if not self._vivo():
                return
            time.sleep(0.25)

    def _vivo(self) -> bool:
        try:
            return self.http.get(self.base + "/salud", timeout=1.5).ok
        except requests.RequestException:
            return False

    def _leer_salida(self, p: subprocess.Popen):
        archivo = None
        try:
            CARPETA_REGISTROS.mkdir(parents=True, exist_ok=True)
            archivo = open(CARPETA_REGISTROS / "minecraft_jugador.log", "a", encoding="utf-8")
            archivo.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
        except OSError:
            archivo = None
        try:
            for linea in p.stdout or []:
                linea = linea.rstrip()
                if not linea or "deprecated" in linea.lower():
                    continue
                self.salida.append(linea)
                if archivo:
                    archivo.write(linea + "\n")
                    archivo.flush()
        finally:
            if archivo:
                archivo.close()

    # ------------------------------------------------------------------- vigilar ----
    def _vigilar(self):
        siguiente_estado = 0.0
        while not self._parar.is_set():
            p = self.proceso
            if not p or p.poll() is not None:
                break
            try:
                r = self.http.get(self.base + "/eventos", params={"desde": self.ultimo_id}, timeout=4)
                for ev in r.json().get("eventos", []):
                    self.ultimo_id = max(self.ultimo_id, int(ev.get("id", 0)))
                    self._al_evento(ev)
                if time.time() >= siguiente_estado:
                    self.bot = self.http.get(self.base + "/estado", timeout=4).json()
                    siguiente_estado = time.time() + 1.5
                    if self.fase == "conectando" and self.bot.get("conectado"):
                        self.fase = "jugando"
                    elif self.fase == "jugando" and not self.bot.get("conectado"):
                        self.fase = "conectando"
                    self._emitir_estado()
            except (requests.RequestException, ValueError):
                pass
            self._parar.wait(0.7)
        # el proceso ha terminado (o se ha pedido parar)
        codigo = self.proceso.poll() if self.proceso else None
        inesperado = not self.parada_pedida and codigo not in (0, None)
        self.proceso = None
        self.bot = {}
        self.codigo_ms = None
        if inesperado:
            ult = " · ".join(list(self.salida)[-2:])
            self._poner_fase("error", f"El bot se ha cerrado (código {codigo}). {ult}".strip())
            self._aviso("El bot de Minecraft se ha cerrado", ult or f"código {codigo}", "error")
        else:
            self._poner_fase("apagado")
        self.s.nucleo.log("⛏ Modo Jugador parado.")

    def _al_evento(self, ev: dict):
        tipo = ev.get("tipo")
        if tipo == "clave_nueva":
            # contraseña inventada para un servidor no premium: se guarda para la próxima vez
            self.datos["claves"][self._clave_servidor()] = ev.get("clave")
            self._guardar()
            return
        if tipo == "codigo_microsoft":
            self.codigo_ms = {"url": ev.get("url"), "codigo": ev.get("codigo"),
                              "hasta": time.time() + float(ev.get("caduca") or 900)}
            self._aviso("Inicia sesión con Microsoft", f"Abre {ev.get('url')} y escribe el código {ev.get('codigo')}.", "aviso")
            self._emitir_estado()
        elif tipo == "conectado":
            self.codigo_ms = None
        elif tipo == "partida_fin":
            self._apuntar_partida(ev)
        elif tipo == "expulsado":
            if ev.get("motivo") in ("ban", "bot"):
                titulo = "Baneado en el servidor" if ev.get("motivo") == "ban" else "El servidor ha echado al bot"
                self._aviso(titulo, str(ev.get("texto") or "")[:300], "error")
        elif tipo == "detenido":
            motivo = str(ev.get("motivo") or "")
            if motivo == "baneado":
                self.parada_pedida = True
                threading.Thread(target=self.parar, kwargs={"ya": True}, daemon=True).start()
            if motivo and motivo != "me lo han pedido":
                self._aviso("El bot de Minecraft ha parado", motivo, "info" if "partidas" in motivo else "aviso")
        limpio = {k: v for k, v in ev.items() if k not in PRIVADOS}
        self.eventos.append(limpio)
        self.s.emitir({"t": "jugador_evento", "evento": limpio})

    def _apuntar_partida(self, ev: dict):
        st = ev.get("stats") or {}
        r = ev.get("resultado")
        tot = self.datos["total"]
        tot["partidas"] += 1
        if r == "victoria":
            tot["victorias"] += 1
        elif r == "derrota":
            tot["derrotas"] += 1
        for k in ("kills", "finales", "camas", "muertes"):
            tot[k] += int(st.get(k) or 0)
        estilo = ev.get("estilo")
        if estilo == "adaptativo":
            estilo = self.estilo_partida
        if estilo in ESTILOS and r in ("victoria", "derrota"):
            grupo = self.datos["estilos"].setdefault(self._clave_estilos(), {})
            g, n = grupo.get(estilo, [0, 0])
            grupo[estilo] = [g + (r == "victoria"), n + 1]
        self.datos["ultimas"] = (self.datos["ultimas"] + [{
            "ts": round(time.time()), "resultado": r, "estilo": estilo, "duracion": ev.get("duracion"),
            "kills": st.get("kills", 0), "finales": st.get("finales", 0), "camas": st.get("camas", 0),
            "muertes": st.get("muertes", 0)}])[-30:]
        self._guardar()
        texto = f"{st.get('kills', 0)} kills, {st.get('finales', 0)} finales, {st.get('camas', 0)} camas"
        if estilo:
            texto += f" · estilo {estilo}"
        # al móvil, como mucho un resultado cada 15 min (jugando sin parar no se gasta el cupo diario de avisos);
        # todos quedan en la campana de avisos
        push = time.time() - self._ultimo_push_resultado >= 15 * 60
        if push and r in ("victoria", "derrota"):
            self._ultimo_push_resultado = time.time()
        if r == "victoria":
            self._aviso("🏆 Victoria en Bedwars", texto, "ok", push)
        elif r == "derrota":
            self._aviso("Derrota en Bedwars", texto, "aviso", push)
        # adaptativo: el estilo de la próxima partida, con lo aprendido de esta
        if self.cfg.get("estilo") == "adaptativo":
            self.estilo_partida = self.elegir_estilo()
            self._al_bot("/ajustes", {"estilo_partida": self.estilo_partida})
        self._emitir_estado()

    def elegir_estilo(self) -> str:
        """Muestreo de Thompson: cada estilo saca un número al azar según sus victorias y derrotas; gana el mayor."""
        grupo = self.datos["estilos"].get(self._clave_estilos(), {})
        mejor, valor = "equilibrado", -1.0
        for e in ESTILOS:
            g, n = grupo.get(e, [0, 0])
            x = random.betavariate(1 + g, 1 + max(0, n - g))
            if x > valor:
                mejor, valor = e, x
        return mejor

    # ------------------------------------------------------------------- mandos ----
    def _al_bot(self, ruta: str, cuerpo: dict | None = None) -> bool:
        if not self.proceso or self.proceso.poll() is not None:
            return False
        try:
            return self.http.post(self.base + ruta, json=cuerpo or {}, timeout=4).ok
        except requests.RequestException:
            return False

    def parar(self, ya: bool = True):
        """`ya`: sale ahora mismo; si no, termina la partida en curso y luego sale."""
        if not ya:
            if not self._al_bot("/terminar"):
                return self.parar(True)
            self._emitir_estado()
            return
        self.parada_pedida = True
        self._parar.set()
        if self.fase not in ("apagado", "error"):
            self._poner_fase("parando")
        self._al_bot("/salir")
        self._matar()
        if self._hilo and self._hilo.is_alive() and self._hilo is not threading.current_thread():
            self._hilo.join(5)
        self.proceso = None
        self.bot = {}
        self.codigo_ms = None
        self._poner_fase("apagado")

    def _matar(self):
        p = self.proceso
        if not p or p.poll() is not None:
            return
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass

    def pausa(self, pausa: bool) -> bool:
        return self._al_bot("/pausa", {"pausa": bool(pausa)})

    def decir(self, texto: str) -> bool:
        texto = " ".join(str(texto or "").split())[:100]
        return bool(texto) and self._al_bot("/decir", {"texto": texto})

    def ajustes_en_vivo(self, cambios: dict):
        """Estilo, puente, modalidad y número de partidas se pueden cambiar con el bot jugando."""
        al_bot = {}
        if cambios.get("estilo") in (*ESTILOS, "adaptativo"):
            al_bot["estilo"] = cambios["estilo"]
            if cambios["estilo"] == "adaptativo":
                self.estilo_partida = self.elegir_estilo()
                al_bot["estilo_partida"] = self.estilo_partida
        if cambios.get("puente") in PUENTES:
            al_bot["puente"] = cambios["puente"]
        if cambios.get("modalidad") in MODALIDADES:
            al_bot["modalidad"] = cambios["modalidad"]
        if "partidas" in cambios:
            al_bot["partidas"] = int(cambios["partidas"] or 0)
        if al_bot:
            self._al_bot("/ajustes", al_bot)

    def borrar_estadisticas(self):
        self.datos.update(total=_estadisticas_vacias(), estilos={}, ultimas=[])
        self._guardar()
        self._emitir_estado()

    def detener(self):
        """Al cerrar PilotoPC: el bot no se queda jugando solo."""
        if self.proceso:
            self.parar(True)


# ======================================================================================= API ====
def _j(request) -> Jugador:
    x = request.app["servidor"].extras.get("jugador")
    if x is None:
        raise web.HTTPServiceUnavailable(text='{"ok": false, "error": "No disponible en este PC."}',
                                         content_type="application/json")
    return x


def _json(datos, estado: int = 200) -> web.Response:
    from ..servidor.rutas import _json as j
    return j(datos, estado)


async def _cuerpo(request) -> dict:
    try:
        d = await request.json()
    except (ValueError, UnicodeDecodeError):
        return {}
    return d if isinstance(d, dict) else {}


async def ver(request):
    j = _j(request)
    return _json({**j.resumen(), "eventos": list(j.eventos)[-150:]})


async def empezar(request):
    j = _j(request)
    try:
        j.empezar()
    except RuntimeError as e:
        return _json({"ok": False, "error": str(e)}, 409)
    return _json({"ok": True})


async def parar(request):
    j = _j(request)
    d = await _cuerpo(request)
    await request.app["servidor"].en_hilo(j.parar, bool(d.get("ya", True)))
    return _json({"ok": True})


async def pausa(request):
    d = await _cuerpo(request)
    ok = await request.app["servidor"].en_hilo(_j(request).pausa, bool(d.get("pausa")))
    return _json({"ok": ok}, 200 if ok else 409)


async def decir(request):
    d = await _cuerpo(request)
    ok = await request.app["servidor"].en_hilo(_j(request).decir, d.get("texto", ""))
    return _json({"ok": ok}, 200 if ok else 409)


async def en_vivo(request):
    d = await _cuerpo(request)
    await request.app["servidor"].en_hilo(_j(request).ajustes_en_vivo, d)
    return _json({"ok": True})


async def borrar_estadisticas(request):
    _j(request).borrar_estadisticas()
    return _json({"ok": True})


def registrar(app: web.Application):
    r = app.router
    r.add_get("/api/jugador", ver)
    r.add_post("/api/jugador/empezar", empezar)
    r.add_post("/api/jugador/parar", parar)
    r.add_post("/api/jugador/pausa", pausa)
    r.add_post("/api/jugador/decir", decir)
    r.add_post("/api/jugador/en_vivo", en_vivo)
    r.add_delete("/api/jugador/estadisticas", borrar_estadisticas)

