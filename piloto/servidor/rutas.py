"""API REST de PilotoPC 2.0. Todas las rutas (salvo /api/hola y /api/vincular) requieren estar autorizado."""
from __future__ import annotations

import json
import os
import platform
import socket
import sys
import threading
import time

from aiohttp import web

from .. import VERSION, encender as encendido, tareas
from ..config import CARPETA_REGISTROS, CARPETA_RESULTADOS
from ..nucleo import MODOS
from ..util import a_entero, a_float
from . import ajustes
from .descubrir import ips_locales

MODELOS_SUGERIDOS = ["qwen3-vl:8b-instruct", "qwen3-vl:4b-instruct", "qwen3-vl:2b-instruct", "qwen3-vl:8b",
                     "qwen3-vl:4b", "qwen3-vl:30b", "qwen2.5vl:7b", "gemma3:12b"]


def _json(datos, estado: int = 200) -> web.Response:
    return web.json_response(datos, status=estado, dumps=lambda d: json.dumps(d, ensure_ascii=False),
                             headers={"Cache-Control": "no-store"})


def _error(texto: str, estado: int = 400, **extra) -> web.Response:
    return _json({"ok": False, "error": texto, **extra}, estado)


async def _cuerpo(request: web.Request) -> dict:
    try:
        d = await request.json()
    except (ValueError, UnicodeDecodeError):
        return {}
    return d if isinstance(d, dict) else {}


def _srv(request):
    return request.app["servidor"]


def _es_local(request) -> bool:
    return request.get("quien", {}).get("tipo") == "local"


def _origen(request) -> str:
    q = request.get("quien", {})
    return "pc" if q.get("tipo") == "local" else f"{q.get('tipo', 'remoto')}:{q.get('nombre', '')}"


# ------------------------------------------------------------------------------- básicas ----
async def hola(request):
    s = _srv(request)
    return _json(s.presentacion(s.via(request)))


async def sesion(request):
    s = _srv(request)
    return _json({"quien": request["quien"], "pc": {"id": s.pc["id"], "nombre": socket.gethostname()},
                  "version": VERSION, "arranque": s.arranque})


async def sesion_pin(request):
    s = _srv(request)
    q = request["quien"]
    if q["tipo"] != "navegador":
        return _json({"ok": True})
    d = await _cuerpo(request)
    disp = next((x for x in s.dispositivos._lista if x["id"] == q["id"]), None)
    if not disp:
        return _error("Dispositivo desconocido", 401)
    ok, motivo = s.dispositivos.validar_pin(disp, str(d.get("pin", "")), s.cfg_remoto.get("pin", ""))
    if not ok:
        s.nucleo.log(f"🔐 PIN incorrecto desde el navegador «{q['nombre']}».", "aviso")
    if ok:
        return _json({"ok": True})
    return _json({"ok": False, "error": motivo, "codigo": "pin"}, 401)


async def sesion_salir(request):
    """«Olvidar este navegador/móvil»: además de borrar la llave allí, se desvincula aquí (no queda colgada)."""
    s = _srv(request)
    q = request["quien"]
    if q["tipo"] == "local":
        return _json({"ok": True})
    d = s.dispositivos.buscar(q["id"])
    if d and s.dispositivos.revocar(q["id"]):
        s.seguridad.anotar("desvinculado", f"«{d['nombre']}» cerró su sesión", dispositivo=q["id"],
                           ip=s.ip_cliente(request), via=s.via(request))
        s.nucleo.log(f"🔐 «{d['nombre']}» cerró su sesión y se desvinculó.")
    return _json({"ok": True})


async def estado(request):
    s = _srv(request)
    return _json({**s.nucleo.estado(), "version": VERSION, "arranque": s.arranque,
                  "conexiones": len(s.clientes)})


async def registro(request):
    desde = a_entero(request.query.get("desde"), 0) or 0
    return _json({"lineas": _srv(request).nucleo.registro.desde(desde)[-1000:]})


async def sistema(request):
    s = _srv(request)
    monitores = []
    try:
        from ..util import abrir_mss
        with abrir_mss() as m:
            monitores = [{"n": i, "ancho": x["width"], "alto": x["height"], "x": x["left"], "y": x["top"]}
                         for i, x in enumerate(m.monitors) if i > 0]
    except Exception:
        pass
    tunel = s.extras.get("tunel")
    act = s.extras.get("actualizador")
    return _json({
        "actualizacion": act.estado if act else None,
        "version": VERSION, "nombre": socket.gethostname(), "pc": s.pc["id"], "puerto": s.puerto,
        "remoto": s.remoto_activo, "lan": s.urls_lan(), "ips": ips_locales(),
        "tunel": tunel.estado() if tunel else None,
        "monitores": monitores, "python": platform.python_version(), "so": platform.platform(),
        "es_windows": sys.platform.startswith("win"), "app_android": s.presentacion().get("app_android"),
    })


# --------------------------------------------------------------------------- trabajos ----
def _trabajo_de(d: dict, origen: str) -> dict:
    return {
        "modo": d.get("modo", "navegador"),
        "instruccion": str(d.get("instruccion", ""))[:4000],
        "repeticiones": max(0, a_entero(d.get("repeticiones"), 1)),
        "intervalo": max(0.0, a_float(d.get("intervalo"), 0.0) or 0.0),
        "max_pasos": max(1, min(500, a_entero(d.get("max_pasos"), 40) or 40)),
        "simular": bool(d.get("simular")),
        "escuchar": bool(d.get("escuchar")),
        "url_inicial": str(d.get("url_inicial", ""))[:500],
        "origen": origen,
    }


async def ejecutar(request):
    s = _srv(request)
    n = s.nucleo
    d = await _cuerpo(request)
    trabajo = _trabajo_de(d, _origen(request))
    if trabajo["modo"] not in MODOS:
        return _error(f"Modo desconocido: {trabajo['modo']}")
    cm = n.cfg["minecraft"]
    if trabajo["modo"] == "minecraft" and cm.get("submodo") == "bot" and cm.get("escuchar_chat") and "escuchar" not in d:
        trabajo["escuchar"] = True
    if not trabajo["instruccion"].strip() and not trabajo["escuchar"]:
        return _error("Escribe qué quieres que haga.")
    if not _es_local(request):
        n.log(f"📱 Orden desde «{request['quien']['nombre']}» ({trabajo['modo']}): {trabajo['instruccion'][:100]}")
    usa_pantalla = trabajo["modo"] == "escritorio" or (trabajo["modo"] == "minecraft" and cm.get("submodo") == "pantalla")
    if usa_pantalla and s.shell and n.cfg["escritorio"].get("minimizar_ventana", True):
        s.shell.apartar_ventana_durante_tarea()
        if trabajo["modo"] == "minecraft" and _es_local(request):
            n.log("⏳ Tienes 3 segundos para poner Minecraft delante…")
            error = n.bloqueo or (n.ocupado and "Ya hay una tarea en marcha. Detenla primero.") or None
            if not error:
                threading.Timer(3, lambda: _lanzar_tarde(s, trabajo)).start()
                return _json({"ok": True, "en": 3})
    error = n.ejecutar(trabajo)
    if error and s.shell:
        s.shell.devolver_ventana()
    return _json({"ok": not error, "error": error}, 200 if not error else 409)


def _lanzar_tarde(s, trabajo):
    error = s.nucleo.ejecutar(trabajo)
    if error:
        s.nucleo.log(f"⚠ {error}", "aviso")
        if s.shell:
            s.shell.devolver_ventana()


async def detener(request):
    s = _srv(request)
    n = s.nucleo
    if not _es_local(request):
        n.log(f"📱 Detener pedido desde «{request['quien']['nombre']}».")
    n.detener()
    macros = s.extras.get("macros")
    if macros:                       # «Detener» también para una macro o una grabación en el PC
        macros.detener()
        macros.parar_grabacion_pc()
    return _json({"ok": True})


# ---------------------------------------------------------------------------- tareas ----
async def tareas_lista(request):
    return _json({"tareas": _srv(request).nucleo.tareas})


async def tareas_guardar(request):
    n = _srv(request).nucleo
    d = await _cuerpo(request)
    nombre = str(d.get("nombre", "")).strip()[:80]
    if not nombre:
        return _error("Ponle un nombre a la tarea.")
    t = _trabajo_de(d, "pc")
    if not t["instruccion"].strip():
        return _error("La tarea necesita una instrucción.")
    tarea = {"nombre": nombre, **{k: t[k] for k in ("modo", "instruccion", "repeticiones", "intervalo", "max_pasos")},
             "url_inicial": t["url_inicial"] if t["modo"] == "navegador" else ""}
    existia = tareas.buscar(n.tareas, nombre) is not None
    n.tareas = tareas.poner(n.tareas, tarea)
    n.guardar_tareas()
    n.log(f"💾 Tarea guardada: {nombre}" + (" (sustituye a la anterior)" if existia else ""))
    _srv(request).emitir({"t": "tareas"})
    return _json({"ok": True, "tareas": n.tareas})


async def tareas_borrar(request):
    n = _srv(request).nucleo
    nombre = request.match_info["nombre"]
    antes = len(n.tareas)
    n.tareas = [t for t in n.tareas if t["nombre"] != nombre]
    if len(n.tareas) == antes:
        return _error("No existe esa tarea.", 404)
    n.guardar_tareas()
    _srv(request).emitir({"t": "tareas"})
    return _json({"ok": True, "tareas": n.tareas})


async def tareas_ejecutar(request):
    n = _srv(request).nucleo
    d = await _cuerpo(request)
    nombre = str(d.get("nombre", ""))
    if not _es_local(request):
        n.log(f"📱 Tarea desde «{request['quien']['nombre']}»: {nombre}")
    error = n.ejecutar_tarea_guardada(nombre, origen=_origen(request))
    return _json({"ok": not error, "error": error}, 200 if not error else 409)


# ---------------------------------------------------------------------------- ajustes ----
async def config_leer(request):
    s = _srv(request)
    return _json({"valores": ajustes.leer(s.nucleo.cfg), "esquema": _esquema(),
                  "solo_local": sorted(f"{a}.{b}" for a, b in ajustes.SOLO_LOCAL), "es_local": _es_local(request),
                  "pin": s.cfg_remoto.get("pin") if _es_local(request) else None})


def _esquema() -> dict:
    res = {}
    for seccion, campos in ajustes.AJUSTES.items():
        res[seccion] = {}
        for clave, tipo in campos.items():
            if isinstance(tipo, str):
                res[seccion][clave] = {"tipo": tipo}
            elif tipo[0] == "opcion":
                res[seccion][clave] = {"tipo": "opcion", "valores": tipo[1]}
            else:
                res[seccion][clave] = {"tipo": tipo[0], "min": tipo[1], "max": tipo[2]}
    return res


async def config_cambiar(request):
    s = _srv(request)
    d = await _cuerpo(request)
    cambiados, errores = await s.en_hilo(s.cambiar_ajustes, d, _es_local(request))
    if errores and not cambiados:
        return _error("Hay ajustes que no son válidos.", 400, errores=errores)
    return _json({"ok": True, "cambiados": cambiados, "errores": errores, "valores": ajustes.leer(s.nucleo.cfg)})


async def app_salir(request):
    """«Cerrar PilotoPC del todo» desde la ventana del PC (también apaga el motor de IA)."""
    s = _srv(request)
    if not _es_local(request) or not s.shell:
        return _error("Solo se puede cerrar desde la ventana del PC.", 403)
    threading.Timer(0.3, lambda: s.shell.salir(preguntar=False)).start()
    return _json({"ok": True})


async def pin_nuevo(request):
    """Cambia el PIN que piden los navegadores de otros PC (solo desde la ventana del PC)."""
    s = _srv(request)
    if not _es_local(request):
        return _error("El PIN solo se puede cambiar desde la ventana del PC.", 403)
    import secrets
    pin = f"{secrets.randbelow(10**6):06d}"
    s.nucleo.cfg["remoto"]["pin"] = pin
    s.nucleo.guardar_config()
    s.nucleo.log("🔐 PIN para navegadores cambiado.")
    return _json({"ok": True, "pin": pin})


async def pantalla_cortar(request):
    """Desde la ventana del PC: echa a quien esté viendo la pantalla u oyendo el sonido."""
    s = _srv(request)
    if not _es_local(request):
        return _error("Solo desde la ventana del PC.", 403)
    p = s.extras.get("pantalla")
    if p:
        await p.cortar()
        s.nucleo.log("✋ Conexiones a la pantalla cortadas desde el PC.", "aviso")
    return _json({"ok": True})


async def abrir_carpeta(request):
    """Abre en el Explorador la carpeta de resultados o de registros (solo en el PC)."""
    if not _es_local(request):
        return _error("Solo desde la ventana del PC.", 403)
    d = await _cuerpo(request)
    carpeta = {"resultados": CARPETA_RESULTADOS, "registros": CARPETA_REGISTROS}.get(str(d.get("que")))
    if carpeta is None:
        return _error("Carpeta desconocida.")
    carpeta.mkdir(parents=True, exist_ok=True)
    import subprocess
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(carpeta))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open" if sys.platform != "darwin" else "open", str(carpeta)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        return _error(f"No pude abrir la carpeta: {e}", 500)
    return _json({"ok": True})


# ------------------------------------------------------------------------ modelo de IA ----
async def modelos(request):
    n = _srv(request).nucleo
    try:
        instalados = await _srv(request).en_hilo(n.cliente_llm().listar_modelos)
    except Exception:  # noqa: BLE001
        instalados = []
    return _json({"instalados": instalados, "sugeridos": MODELOS_SUGERIDOS, "estado": n.estado_modelo,
                  "actual": n.cfg["llm"].get("modelo"), "texto": n.cfg["llm"].get("modelo_texto")})


async def modelo_comprobar(request):
    n = _srv(request).nucleo
    threading.Thread(target=n.comprobar_modelo, daemon=True).start()
    return _json({"ok": True})


async def modelo_descargar(request):
    n = _srv(request).nucleo
    d = await _cuerpo(request)
    nombres = [str(x)[:100] for x in d.get("nombres", []) if str(x).strip()] or None
    if n.estado_modelo.get("descargando"):
        return _error("Ya hay una descarga en marcha.", 409)
    threading.Thread(target=n.descargar_modelos, args=(nombres,), daemon=True).start()
    return _json({"ok": True})


# --------------------------------------------------------------------------- 🩺 y más ----
async def diagnostico_lanzar(request):
    error = _srv(request).nucleo.diagnosticar()
    return _json({"ok": not error, "error": error}, 200 if not error else 409)


async def diagnostico_leer(request):
    archivo = CARPETA_REGISTROS / "diagnostico.json"
    try:
        return _json(json.loads(archivo.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return _json({"resultados": [], "fecha": None})


async def minecraft_lan(request):
    s = _srv(request)
    mundos = await s.en_hilo(s.nucleo.detectar_lan)
    return _json({"ok": bool(mundos), "mundos": mundos})


async def minecraft_desconectar(request):
    _srv(request).nucleo.desconectar_bot()
    return _json({"ok": True})


async def resultados_lista(request):
    archivos = []
    if CARPETA_RESULTADOS.exists():
        for f in sorted(CARPETA_RESULTADOS.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)[:200]:
            st = f.stat()
            archivos.append({"nombre": f.name, "bytes": st.st_size, "fecha": st.st_mtime})
    return _json({"archivos": archivos})


async def resultados_leer(request):
    nombre = request.match_info["nombre"]
    archivo = (CARPETA_RESULTADOS / nombre).resolve()
    if CARPETA_RESULTADOS.resolve() not in archivo.parents or not archivo.is_file():
        return _error("No existe ese resultado.", 404)
    return _json({"nombre": archivo.name, "texto": archivo.read_text(encoding="utf-8", errors="replace")[-200_000:]})


async def actualizar(request):
    act = _srv(request).extras.get("actualizador")
    if not act:
        return _error("Las actualizaciones no están disponibles en este modo.", 409)
    error = act.buscar(automatica=False)
    return _json({"ok": not error, "error": error, "estado": act.estado}, 200 if not error else 409)


# ---------------------------------------------------------------------- dispositivos ----
async def dispositivos_lista(request):
    s = _srv(request)
    return _json({"dispositivos": s.dispositivos.lista(), "yo": request["quien"].get("id")})


async def dispositivos_borrar(request):
    s = _srv(request)
    id_ = request.match_info["id"]
    q = request["quien"]
    if q["tipo"] == "navegador" and q["id"] != id_:
        return _error("Desde un navegador solo puedes desvincular ese mismo navegador.", 403)
    d = s.dispositivos.buscar(id_)
    if not d or not s.dispositivos.revocar(id_):
        return _error("No existe ese dispositivo.", 404)
    s.nucleo.log(f"🔐 Dispositivo desvinculado: «{d['nombre']}».")
    s.seguridad.anotar("desvinculado", f"«{d['nombre']}» desvinculado" + (" (él mismo)" if q["id"] == id_ else ""),
                       dispositivo=id_, por=q.get("nombre"))
    await _cerrar_conexiones_de(s, id_)
    return _json({"ok": True, "dispositivos": s.dispositivos.lista()})


async def dispositivos_borrar_todos(request):
    """Plan «he perdido el móvil»: fuera todos, claves de la cita nuevas y dirección del túnel nueva."""
    s = _srv(request)
    if not _es_local(request):
        return _error("Solo se puede hacer desde la ventana del PC.", 403)
    ids = [d["id"] for d in s.dispositivos.lista()]
    n = s.dispositivos.revocar_todos()
    s.cita.rotar()
    s.tunel.reiniciar()
    for id_ in ids:
        await _cerrar_conexiones_de(s, id_)
    s.nucleo.log(f"🔐 Todos los dispositivos desvinculados ({n}); claves y dirección del túnel renovadas.", "aviso")
    s.seguridad.anotar("desvinculado", f"Todos los dispositivos desvinculados ({n}) y claves renovadas")
    return _json({"ok": True, "n": n, "dispositivos": []})


async def seguridad(request):
    s = _srv(request)
    if request["quien"]["tipo"] == "navegador":
        return _error("Solo desde el PC o desde un móvil vinculado.", 403)
    return _json({"eventos": s.seguridad.lista()})


async def movil_cita(request):
    """Para la app del móvil (ya vinculada): cómo encontrar este PC desde fuera (la cita) y en la WiFi.
    Así se pone al día si se vinculó con el código corto o si el PC cambió la clave de la cita."""
    s = _srv(request)
    if request["quien"]["tipo"] != "movil":
        return _error("Solo para la app del móvil.", 403)
    tunel = s.extras.get("tunel")
    datos = tunel.datos_qr() if tunel else {"tun": None, "cita": None}
    try:   # para que el móvil pueda encender el PC cuando esté apagado (app 2.1+)
        encender = encendido.para_movil()
    except Exception:
        encender = []
    return _json({"pc": {"id": s.pc["id"], "nombre": socket.gethostname()}, "lan": s.urls_lan(), "encender": encender,
                  **datos})


# ------------------------------------------------------------------- manejar el móvil ----
def _espejo(request):
    e = _srv(request).extras.get("espejo")
    if e is None:
        raise web.HTTPServiceUnavailable(text="sin espejo")
    return e


async def espejo_lista(request):
    """Los móviles vinculados: cuál comparte su pantalla, cuál tiene la app abierta… (para la vista «Móvil»)."""
    if request["quien"]["tipo"] == "movil":
        return _error("Esto se maneja desde el PC.", 403)
    return _json({"moviles": _espejo(request).lista()})


async def espejo_pedir(request):
    """Pedir a un móvil que comparta su pantalla (le llega a la app abierta o como aviso)."""
    if request["quien"]["tipo"] == "movil":
        return _error("Esto se maneja desde el PC.", 403)
    d = await _cuerpo(request)
    r = _espejo(request).pedir(str(d.get("movil") or ""), request["quien"])
    return _json(r, 200 if r.get("ok") else 404)


async def espejo_parar(request):
    """«Dejar de compartir» desde el PC (o desde el propio móvil)."""
    q = request["quien"]
    d = await _cuerpo(request)
    movil = q["id"] if q["tipo"] == "movil" else str(d.get("movil") or "")
    ok = await _espejo(request).parar(movil)
    return _json({"ok": ok})


async def encender_estado(request):
    """Encender el PC desde el móvil: la tarjeta de red, cómo está Windows y qué falta."""
    s = _srv(request)
    if request["quien"]["tipo"] == "navegador":
        return _error("Solo desde el PC o desde un móvil vinculado.", 403)
    return _json(await s.en_hilo(s.encendido.estado, request.query.get("fresco") == "1"))


async def encender_preparar(request):
    """Prepara Windows (tarjeta de red + Inicio rápido). Pide permiso de administrador en la pantalla del PC."""
    s = _srv(request)
    if not _es_local(request):
        return _error("Hazlo desde el propio PC: Windows pide permiso de administrador en su pantalla.", 403,
                      codigo="solo_pc")
    if s.encendido.preparando:
        return _error("Ya lo estoy preparando: acepta el permiso de Windows.", 409)
    r = await s.en_hilo(s.encendido.preparar)
    if r.get("ok"):
        s.nucleo.log("🔌 Windows preparado para encender el PC desde el móvil.")
    return _json(r, 200 if r.get("ok") or r.get("cancelado") else 500)


async def tunel_reiniciar(request):
    s = _srv(request)
    if request["quien"]["tipo"] == "navegador":
        return _error("Solo desde el PC o desde un móvil vinculado.", 403)
    if not s.remoto_activo:
        return _error("Activa primero «Acceso desde el móvil».", 409, codigo="remoto_off")
    if not s.nucleo.cfg["remoto"].get("tunel", True):
        return _error("Activa «Desde cualquier red» en Ajustes.", 409, codigo="tunel_off")
    if s.via(request) == "tunel":
        return _error("Estás entrando por el propio túnel: si lo reinicio te quedarías sin conexión.", 409)
    s.tunel.reiniciar()
    s.nucleo.log("🌍 Pidiendo una dirección nueva para el túnel…")
    return _json({"ok": True, "tunel": s.tunel.estado()})


async def lanzador(request):
    """El móvil ha escaneado el QR del lanzador (navegador de otro ordenador): el PC le manda, cifrado y por
    la cita, la dirección del túnel y un código de un solo uso. Como en WhatsApp Web."""
    from .. import cita as mod_cita
    s = _srv(request)
    q = request["quien"]
    if q["tipo"] == "navegador":
        return _error("Desde un navegador no se pueden abrir otros.", 403)
    if not s.remoto_activo:
        return _error("Activa primero «Acceso desde el móvil».", 409, codigo="remoto_off")
    d = await _cuerpo(request)
    datos = mod_cita.leer_qr_lanzador(str(d.get("qr", "")))
    if not datos:
        return _error("Ese QR no es de PilotoPC. Abre el lanzador en el otro ordenador y escanea el suyo.", 400,
                      codigo="qr")
    if datos["s"] != s.cita.servidor:
        return _error("El lanzador usa otro servidor de avisos que este PC.", 400, codigo="qr")
    if s.tunel.fase != "disponible" or not s.tunel.url:
        return _error("El acceso desde cualquier red aún no está listo en el PC. Espera unos segundos.", 409,
                      codigo="tunel")
    if not s.limite(f"lanzador:{q['id']}", 6, 60):
        return _error("Demasiados intentos. Espera un minuto.", 429)
    c = s.dispositivos.nuevo_codigo("navegador", minutos=5, nombre_sugerido=datos["n"])
    mensaje = {"v": 2, "tipo": "acceso", "pc": s.pc["id"], "nombre": socket.gethostname(), "url": s.tunel.url,
               "codigo": c["codigo"], "cita": s.cita.datos_qr(), "ts": round(time.time())}
    try:
        await s.en_hilo(mod_cita.publicar, datos["s"], datos["t"],
                        mod_cita.cifrar(datos["k"], datos["t"], mensaje))
    except Exception as e:  # noqa: BLE001
        return _error(f"No pude avisar al otro ordenador ({str(e)[:120]}).", 502)
    s.nucleo.log(f"💻 «{q['nombre']}» abre PilotoPC en otro ordenador ({datos['n']}).")
    return _json({"ok": True, "nombre": datos["n"]})


async def _cerrar_conexiones_de(s, id_: str):
    for c in list(s.clientes):
        if c.quien.get("id") == id_:
            await c.ws.close(code=4401, message=b"desvinculado")
    for cerrar in s.extras.get("al_revocar", []):
        try:
            await cerrar(id_)
        except Exception:  # noqa: BLE001
            pass


async def dispositivos_renombrar(request):
    s = _srv(request)
    d = await _cuerpo(request)
    if not s.dispositivos.renombrar(request.match_info["id"], str(d.get("nombre", ""))):
        return _error("No se pudo renombrar.", 400)
    return _json({"ok": True, "dispositivos": s.dispositivos.lista()})


async def dispositivos_codigo(request):
    """Código de vinculación (para el QR). Lo pide la ventana del PC o un móvil ya vinculado."""
    s = _srv(request)
    q = request["quien"]
    d = await _cuerpo(request)
    tipo = "navegador" if d.get("tipo") == "navegador" else "movil"
    if q["tipo"] == "navegador":
        return _error("Desde un navegador no se pueden vincular otros dispositivos.", 403)
    if not s.remoto_activo:
        return _error("Activa primero «Acceso desde el móvil».", 409, codigo="remoto_off")
    v = codigo_vinculacion(s, tipo)
    return _json({"ok": True, **v, "svg": _qr_svg(v["texto"])})


def codigo_vinculacion(s, tipo: str = "movil") -> dict:
    """Crea un código de un solo uso y el texto del QR: «pilotopc://vincular#<datos en base64>»."""
    c = s.dispositivos.nuevo_codigo(tipo)
    datos = {"v": 2, "pc": s.pc["id"], "nombre": socket.gethostname(), "lan": s.urls_lan(),
             "codigo": c["codigo"], "tipo": tipo}
    tunel = s.extras.get("tunel")
    if tunel:
        datos.update(tunel.datos_qr())
    texto = "pilotopc://vincular#" + _b64(json.dumps(datos, separators=(",", ":")))
    return {"caduca": c["caduca"], "texto": texto, "datos": datos, "corto": c["corto"]}


async def vincular(request):
    """Público: canjea un código de vinculación por un token propio del dispositivo."""
    s = _srv(request)
    ip = s.ip_cliente(request)
    if s.seguridad.bloqueada(ip):
        return _error("Demasiados intentos fallidos desde aquí. Espera unos minutos.", 429, codigo="bloqueado")
    if not s.limite(f"vincular:{ip}", 10, 60) or not s.limite("vincular:*", 60, 60):
        return _error("Demasiados intentos. Espera un minuto.", 429)
    if not s.remoto_activo:
        return _error("El acceso remoto está desactivado en el PC.", 403, codigo="remoto_off")
    d = await _cuerpo(request)
    r = s.dispositivos.canjear(str(d.get("codigo", "")), str(d.get("nombre", "")), ip, str(d.get("modelo", "")),
                               temporal=d.get("recordar") is False)
    if not r:
        s.seguridad.fallo(ip, "código de vinculación malo", s.via(request))
        return _error("Código caducado o no válido. Genera uno nuevo en el PC.", 401, codigo="codigo")
    disp, token = r
    s.seguridad.acierto(ip)
    s.seguridad.anotar("vinculado", f"«{disp['nombre']}» vinculado ({'móvil' if disp['tipo'] == 'movil' else 'navegador'})",
                       ip=ip, via=s.via(request), dispositivo=disp["id"])
    s.nucleo.log(f"🔐 Nuevo dispositivo vinculado: «{disp['nombre']}» ({'móvil' if disp['tipo'] == 'movil' else 'navegador'}).",
                 "resultado")
    s.nucleo.emitir({"t": "aviso", "nivel": "ok", "titulo": "Dispositivo vinculado", "texto": disp["nombre"]})
    return _json({"ok": True, "token": token, "dispositivo": disp,
                  "pc": {"id": s.pc["id"], "nombre": socket.gethostname()}})


def _b64(texto: str) -> str:
    import base64
    return base64.urlsafe_b64encode(texto.encode("utf-8")).decode("ascii").rstrip("=")


def _qr_svg(texto: str) -> str:
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return ""
    qr = qrcode.QRCode(border=1, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(texto)
    qr.make(fit=True)
    img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    return img.to_string(encoding="unicode")


async def tiempo(request):
    return _json({"ts": time.time()})


def registrar(app: web.Application):
    r = app.router
    r.add_get("/api/hola", hola)
    r.add_post("/api/vincular", vincular)
    r.add_get("/api/seguridad", seguridad)
    r.add_post("/api/tunel/reiniciar", tunel_reiniciar)
    r.add_get("/api/movil/cita", movil_cita)
    r.add_get("/api/espejo", espejo_lista)
    r.add_post("/api/espejo/pedir", espejo_pedir)
    r.add_post("/api/espejo/parar", espejo_parar)
    r.add_get("/api/encender", encender_estado)
    r.add_post("/api/encender/preparar", encender_preparar)
    r.add_post("/api/lanzador", lanzador)
    r.add_get("/api/sesion", sesion)
    r.add_post("/api/sesion/pin", sesion_pin)
    r.add_post("/api/sesion/salir", sesion_salir)
    r.add_get("/api/estado", estado)
    r.add_get("/api/registro", registro)
    r.add_get("/api/sistema", sistema)
    r.add_get("/api/tiempo", tiempo)
    r.add_post("/api/ejecutar", ejecutar)
    r.add_post("/api/detener", detener)
    r.add_get("/api/tareas", tareas_lista)
    r.add_put("/api/tareas", tareas_guardar)
    r.add_delete("/api/tareas/{nombre}", tareas_borrar)
    r.add_post("/api/tareas/ejecutar", tareas_ejecutar)
    r.add_get("/api/config", config_leer)
    r.add_patch("/api/config", config_cambiar)
    r.add_get("/api/modelos", modelos)
    r.add_post("/api/modelo/comprobar", modelo_comprobar)
    r.add_post("/api/modelo/descargar", modelo_descargar)
    r.add_post("/api/diagnostico", diagnostico_lanzar)
    r.add_get("/api/diagnostico", diagnostico_leer)
    r.add_post("/api/minecraft/lan", minecraft_lan)
    r.add_post("/api/minecraft/desconectar", minecraft_desconectar)
    r.add_get("/api/resultados", resultados_lista)
    r.add_get("/api/resultados/{nombre}", resultados_leer)
    r.add_post("/api/app/salir", app_salir)
    r.add_post("/api/pin/nuevo", pin_nuevo)
    r.add_post("/api/abrir", abrir_carpeta)
    r.add_post("/api/pantalla/cortar", pantalla_cortar)
    r.add_post("/api/actualizar", actualizar)
    r.add_get("/api/dispositivos", dispositivos_lista)
    r.add_delete("/api/dispositivos/{id}", dispositivos_borrar)
    r.add_patch("/api/dispositivos/{id}", dispositivos_renombrar)
    r.add_post("/api/dispositivos/codigo", dispositivos_codigo)
    r.add_post("/api/dispositivos/desvincular-todos", dispositivos_borrar_todos)
