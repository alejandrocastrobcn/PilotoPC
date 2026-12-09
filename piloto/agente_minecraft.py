"""Minecraft: puente con el bot (Node.js + mineflayer) y agente de IA que lo maneja."""
from __future__ import annotations

import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time

import requests

from .agente_base import AgenteBase, TareaCancelada
from .config import CARPETA_BOT
from .util import RUTAS_NODE, RUTAS_NPM, a_float, buscar_programa

ACCIONES = ["decir", "ir_a", "ir_a_jugador", "seguir", "parar", "recolectar", "buscar", "minar", "colocar",
            "craftear", "fundir", "equipar", "atacar", "comer", "dar", "tirar", "guardar", "sacar", "dormir",
            "mirar", "saltar", "esperar", "terminar", "fallar"]

ESQUEMA = {
    "type": "object",
    "properties": {
        "pensamiento": {"type": "string"},
        "accion": {"type": "string", "enum": ACCIONES},
        "texto": {"type": "string"},
        "jugador": {"type": "string"},
        "bloque": {"type": "string"},
        "item": {"type": "string"},
        "objetivo": {"type": "string"},
        "cantidad": {"type": "integer"},
        "x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"},
        "segundos": {"type": "number"},
        "resultado": {"type": "string"},
    },
    "required": ["pensamiento", "accion"],
}

SISTEMA = """Eres {nombre}, un bot dentro de Minecraft Java controlado por IA. Obedeces las órdenes del jugador{dueno}.
El bot ya sabe caminar, abrir caminos, picar, recoger objetos y elegir herramienta solo: tú decides QUÉ hacer con acciones de alto nivel.
En cada paso recibes el ESTADO del bot y eliges UNA acción; luego verás su resultado.

Responde SOLO con un JSON con "pensamiento" (breve) y "accion" con sus parámetros:
- decir {{"texto"}}                           escribe en el chat del juego
- ir_a {{"x","y","z"}}                        (y opcional)
- ir_a_jugador {{"jugador"}}
- seguir {{"jugador"}}                        le sigue continuamente (después puedes "terminar")
- parar {{}}                                  detiene movimiento/seguimiento
- recolectar {{"bloque","cantidad"}}          busca, pica y recoge bloques: "oak_log" o "log" (cualquier tronco), "stone", "coal_ore", "iron_ore", "sand"...
- buscar {{"bloque"}}                         dice dónde hay ese bloque
- minar {{"x","y","z"}}                       pica un bloque concreto
- colocar {{"bloque","x","y","z"}}            coloca un bloque del inventario (sin coordenadas = al lado del bot)
- craftear {{"item","cantidad"}}              usa/coloca una mesa de trabajo si hace falta
- fundir {{"item","cantidad"}}                en un horno cercano (o lo coloca si lo tiene), usa el combustible del inventario
- equipar {{"item"}}
- atacar {{"objetivo"}}                       criatura ("zombie", "cow", "sheep"...) o nombre de jugador
- comer {{}}
- dar {{"item","cantidad","jugador"}}         va hasta el jugador y le lanza los objetos
- tirar {{"item","cantidad"}}
- guardar {{"item","cantidad"}} / sacar {{"item","cantidad"}}   en el cofre más cercano (item "todo" = todo menos herramientas)
- dormir {{}}
- mirar {{"jugador"}} o {{"x","y","z"}}
- saltar {{}}
- esperar {{"segundos"}}
- terminar {{"resultado"}}                    cuando la orden esté CUMPLIDA (resume en una frase)
- fallar {{"resultado"}}                      si es imposible (explica por qué)

Conocimiento de Minecraft (usa los IDs en inglés):
- 1 tronco (oak_log) -> craftear 4 tablones del MISMO tipo de madera (oak_planks, birch_planks, spruce_planks...).
- 2 tablones -> 4 stick. 4 tablones -> crafting_table. wooden_pickaxe = 3 tablones + 2 stick.
- stone_pickaxe = 3 cobblestone + 2 stick (al picar stone se obtiene cobblestone). furnace = 8 cobblestone.
- iron_ore necesita pico de piedra o mejor -> da raw_iron -> fundir raw_iron = iron_ingot. iron_pickaxe = 3 iron_ingot + 2 stick.
- torch = 1 coal + 1 stick (4 antorchas). Para diamantes hace falta pico de hierro.
- Comprueba el inventario antes de craftear y consigue primero lo que falte.
- Si la salud o la comida están bajas, come. De noche hay monstruos.
- Si el jugador dice "ven", "ven aquí" o "sígueme", usa ir_a_jugador o seguir con su nombre.
- Avisa brevemente por el chat (decir) solo cuando sea útil; no lo llenes de mensajes."""


# ------------------------------------------------------------ LAN ----
def detectar_lan(segundos: float = 4.0) -> list[dict]:
    """Escucha los anuncios de 'Abrir en LAN' de Minecraft (224.0.2.60:4445)."""
    encontrados: dict = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", 4445))
        mreq = struct.pack("4sl", socket.inet_aton("224.0.2.60"), socket.INADDR_ANY)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        s.settimeout(0.5)
        fin = time.time() + segundos
        while time.time() < fin:
            try:
                datos, (ip, _) = s.recvfrom(2048)
            except socket.timeout:
                continue
            txt = datos.decode("utf-8", "replace")
            try:
                motd = txt.split("[MOTD]")[1].split("[/MOTD]")[0]
                puerto = int(txt.split("[AD]")[1].split("[/AD]")[0])
            except (IndexError, ValueError):
                continue
            encontrados[(ip, puerto)] = {"host": ip, "puerto": puerto, "mundo": motd}
    finally:
        s.close()
    locales = _ips_locales()
    res = []
    for d in encontrados.values():
        if d["host"] in locales:
            d["host"] = "localhost"
        res.append(d)
    return res


def _ips_locales() -> set:
    ips = {"127.0.0.1"}
    try:
        from .servidor.descubrir import ip_local
        ips.add(ip_local())
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return ips


# ----------------------------------------------------------- puente ----
class PuenteBot:
    """Arranca y habla con minecraft_bot/bot.js."""

    def __init__(self, cfg_mc: dict, log):
        self.cfg = cfg_mc
        self.log = log
        self.proceso: subprocess.Popen | None = None
        self.sesion = requests.Session()
        self.sesion.trust_env = False

    @property
    def base(self):
        return f"http://127.0.0.1:{int(self.cfg.get('puerto_puente', 3001))}"

    def vivo(self) -> bool:
        try:
            return self.sesion.get(self.base + "/salud", timeout=1.5).ok
        except requests.RequestException:
            return False

    def iniciar(self):
        if self.vivo():
            return
        node = buscar_programa("node", RUTAS_NODE)
        if not node:
            raise RuntimeError("No encuentro Node.js. Instálalo desde https://nodejs.org (versión LTS) "
                               "y vuelve a ejecutar INSTALAR.bat")
        if not (CARPETA_BOT / "node_modules" / "mineflayer").exists():
            self.log("📦 Instalando el bot de Minecraft (npm install, solo la primera vez)…")
            npm = buscar_programa("npm", RUTAS_NPM) or shutil.which("npm.cmd")
            if not npm:
                raise RuntimeError("No encuentro npm (viene con Node.js).")
            r = subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=CARPETA_BOT,
                               capture_output=True, text=True, shell=False)
            if r.returncode != 0:
                raise RuntimeError("Falló npm install: " + (r.stderr or r.stdout)[-500:])
        entorno = dict(os.environ)
        entorno["PILOTO_BOT_CONFIG"] = json.dumps({k: self.cfg.get(k) for k in (
            "host", "puerto", "usuario", "auth", "version", "puerto_puente", "dueno", "prefijo", "reconectar")})
        flags = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0
        self.proceso = subprocess.Popen([node, "bot.js"], cwd=CARPETA_BOT, env=entorno, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                        creationflags=flags)
        threading.Thread(target=self._leer_salida, daemon=True).start()
        for _ in range(40):
            if self.vivo():
                return
            if self.proceso.poll() is not None:
                raise RuntimeError("El proceso del bot se cerró al arrancar (mira el registro).")
            time.sleep(0.25)
        raise RuntimeError("El bot no responde.")

    def _leer_salida(self):
        p = self.proceso
        if not p or not p.stdout:
            return
        for linea in p.stdout:
            linea = linea.rstrip()
            if linea and "deprecated event" not in linea:
                self.log(f"⛏ {linea}", "bot")

    def esperar_conexion(self, parar: threading.Event, segundos: float = 90) -> dict:
        fin = time.time() + segundos
        avisado = False
        while time.time() < fin:
            if parar.is_set():
                raise RuntimeError("cancelado")
            e = self.estado()
            if e.get("conectado"):
                return e
            if not avisado and time.time() > fin - segundos + 8:
                self.log("⏳ Esperando a que el bot entre en el mundo… (¿mundo abierto en LAN? ¿puerto correcto?)")
                avisado = True
            if self.proceso and self.proceso.poll() is not None:
                raise RuntimeError("El proceso del bot terminó.")
            parar.wait(1.0)
        raise RuntimeError("El bot no consiguió entrar en el mundo. Revisa host/puerto y el registro.")

    def estado(self) -> dict:
        try:
            return self.sesion.get(self.base + "/estado", timeout=10).json()
        except requests.RequestException as e:
            return {"conectado": False, "error": str(e)}

    def accion(self, nombre: str, args: dict, timeout: float = 450) -> dict:
        cuerpo = {"accion": nombre, **{k: v for k, v in args.items() if v not in (None, "")}}
        try:
            return self.sesion.post(self.base + "/accion", json=cuerpo, timeout=timeout).json()
        except requests.RequestException as e:
            return {"ok": False, "mensaje": f"no se pudo hablar con el bot: {e}"}

    def mensajes(self) -> list[dict]:
        try:
            return self.sesion.get(self.base + "/mensajes", timeout=3).json().get("mensajes", [])
        except requests.RequestException:
            return []

    def parar(self):
        try:
            self.sesion.post(self.base + "/parar", timeout=3)
        except requests.RequestException:
            pass

    def decir(self, texto: str):
        self.accion("decir", {"texto": texto}, timeout=10)

    def detener(self):
        try:
            self.sesion.post(self.base + "/salir", timeout=3)
        except requests.RequestException:
            pass
        if self.proceso and self.proceso.poll() is None:
            try:
                self.proceso.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proceso.kill()
        self.proceso = None


# ----------------------------------------------------------- agente ----
class AgenteMinecraft(AgenteBase):
    nombre = "minecraft"
    usa_vision = False

    def __init__(self, *a, puente: PuenteBot, **k):
        super().__init__(*a, **k)
        self.cm = self.cfg["minecraft"]
        self.puente = puente
        self.max_pasos_defecto = int(self.cm.get("max_pasos", 40))

    def preparar(self):
        self.puente.iniciar()
        e = self.puente.esperar_conexion(self.parar)
        self.log(f"⛏ Bot en el mundo en {e.get('posicion')} · salud {e.get('salud')} · comida {e.get('comida')}")

    def inicio_tarea(self, instruccion):
        self.puente.accion("_reiniciar", {}, timeout=5)

    def prompt_sistema(self) -> str:
        dueno = self.cm.get("dueno")
        return SISTEMA.format(nombre=self.cm.get("usuario", "PilotoBot"),
                              dueno=f" (tu dueño es el jugador «{dueno}»)" if dueno else "")

    def esquema(self) -> dict:
        return ESQUEMA

    def observar(self):
        e = self.puente.estado()
        if e.get("cancelacion_pendiente"):
            raise TareaCancelada("el jugador ha pedido parar")
        if not e.get("conectado"):
            self.puente.esperar_conexion(self.parar, 60)
            e = self.puente.estado()
        inv = ", ".join(f"{k} x{v}" for k, v in e.get("inventario", {}).items()) or "vacío"
        jug = ", ".join(f"{j['nombre']} ({j['distancia']} bloques, en {j.get('pos')})" if j.get("distancia") is not None
                        else f"{j['nombre']} (lejos)" for j in e.get("jugadores", [])) or "ninguno"
        cri = ", ".join(f"{k} x{v['cuantos']} (a {v['distancia']})" for k, v in e.get("criaturas", {}).items()) or "ninguna"
        alr = ", ".join(f"{k} {v}" for k, v in e.get("bloques_alrededor", {}).items())
        uti = ", ".join(f"{k} (a {v['distancia']}, en {v['pos']})" for k, v in e.get("bloques_utiles", {}).items())
        lineas = [
            f"Posición: {e.get('posicion')} · dimensión {e.get('dimension')} · es de {e.get('momento')}",
            f"Salud {e.get('salud')}/20 · Comida {e.get('comida')}/20 · En la mano: {e.get('en_mano')}",
            f"Inventario ({e.get('huecos_libres')} huecos libres): {inv}",
            f"Jugadores: {jug}",
            f"Criaturas cerca: {cri}",
            f"Bloques alrededor (8 bloques): {alr}",
            f"Bloques útiles cercanos (40 bloques): {uti or 'ninguno'}",
        ]
        if e.get("siguiendo"):
            lineas.append(f"Ahora mismo estás SIGUIENDO a {e['siguiendo']}.")
        return "\n".join(lineas), []

    def ejecutar_accion(self, accion: str, d: dict) -> str:
        if accion == "esperar":
            self.esperar(min(a_float(d.get("segundos"), 3.0), 120.0))
            return "esperado"
        if accion not in ACCIONES:
            raise ValueError(f"acción desconocida '{accion}'")
        if self.simular:
            return "simulado"
        args = {k: d.get(k) for k in ("texto", "jugador", "bloque", "item", "objetivo", "cantidad", "x", "y", "z")}
        if accion == "atacar" and not args.get("objetivo"):
            args["objetivo"] = d.get("jugador") or d.get("bloque") or d.get("texto")
        if accion in ("ir_a_jugador", "seguir", "dar") and not args.get("jugador"):
            args["jugador"] = self.cm.get("dueno") or ""
        r = self.puente.accion(accion, args)
        self.comprobar_parada()
        if r.get("ok"):
            return r.get("mensaje", "hecho")
        self.log(f"   ⚠ {r.get('mensaje')}", "aviso")
        return "ERROR: " + str(r.get("mensaje"))
