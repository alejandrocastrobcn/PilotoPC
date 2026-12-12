"""API de los extras (avisos, portapapeles, botones, archivos, macros, programador)."""
from __future__ import annotations

import base64
import binascii
from pathlib import Path
from urllib.parse import quote

from aiohttp import web

from ..util import a_entero, a_float
from .acciones import AccionError, catalogo
from .archivos import IMAGENES, MAX_TROZO, ArchivoError
from .macros import MacroError
from .programador import ProgramaError

INLINE = IMAGENES | {".mp4", ".webm", ".mov", ".m4v", ".mp3", ".m4a", ".ogg", ".wav", ".flac", ".pdf", ".txt"}


def _srv(request):
    return request.app["servidor"]


def _json(datos, estado: int = 200) -> web.Response:
    from ..servidor.rutas import _json as j
    return j(datos, estado)


def _error(texto: str, estado: int = 400, **extra) -> web.Response:
    return _json({"ok": False, "error": texto, **extra}, estado)


async def _cuerpo(request) -> dict:
    try:
        d = await request.json()
    except (ValueError, UnicodeDecodeError):
        return {}
    return d if isinstance(d, dict) else {}


def _quien(request) -> dict:
    return request["quien"]


def _local(request) -> bool:
    return _quien(request).get("tipo") == "local"


def _permite(request, permiso: str) -> bool:
    return _local(request) or bool(_srv(request).nucleo.cfg["remoto"].get(permiso, True))


def _extra(request, nombre: str):
    x = _srv(request).extras.get(nombre)
    if x is None:
        raise web.HTTPServiceUnavailable(text='{"ok": false, "error": "No disponible en este PC."}',
                                         content_type="application/json")
    return x


# ================================================================================== avisos ====
async def avisos_lista(request):
    a = _extra(request, "avisos")
    return _json({"avisos": a.historial(), "error_envio": a.ultimo_error})


async def avisos_vaciar(request):
    _extra(request, "avisos").vaciar()
    return _json({"ok": True})


async def avisos_probar(request):
    s = _srv(request)
    a = _extra(request, "avisos")
    aviso = a.nuevo("pc", "Aviso de prueba", "Si lo ves en el móvil, los avisos funcionan.", nivel="ok", push=False)
    if not s.remoto_activo:
        return _json({"ok": True, "enviado": False, "motivo": "El acceso remoto está apagado."})
    if not any(d.get("tipo") == "movil" for d in s.dispositivos.lista()):
        return _json({"ok": True, "enviado": False, "motivo": "No hay ningún móvil vinculado."})
    ok = await s.en_hilo(a.publicar, aviso)
    return _json({"ok": True, "enviado": ok, "motivo": None if ok else (a.ultimo_error or "No se pudo enviar.")})


# ============================================================================ portapapeles ====
def _con_url(e: dict) -> dict:
    if e.get("tipo") == "imagen" and e.get("id") and not e.get("grande"):
        return {**e, "url": f"/api/portapapeles/imagen/{e['id']}"}
    return e


async def portapapeles_leer(request):
    if not _permite(request, "permitir_portapapeles"):
        return _error("El PC no comparte su portapapeles.", 403)
    p = _extra(request, "portapapeles")
    try:
        e = await _srv(request).en_hilo(p.actual)
    except Exception as ex:  # noqa: BLE001
        return _error(f"No pude leer el portapapeles del PC: {ex}", 500)
    return _json({"actual": _con_url(e), "compartir": p.compartir})


async def portapapeles_historial(request):
    if not _permite(request, "permitir_portapapeles"):
        return _error("El PC no comparte su portapapeles.", 403)
    p = _extra(request, "portapapeles")
    return _json({"historial": [_con_url(e) for e in p.lista()]})


async def portapapeles_imagen(request):
    if not _permite(request, "permitir_portapapeles"):
        return _error("El PC no comparte su portapapeles.", 403)
    png = _extra(request, "portapapeles").imagen(request.match_info["id"])
    if png is None:
        return _error("Esa imagen ya no está.", 404)
    return web.Response(body=png, content_type="image/png", headers={"Cache-Control": "private, max-age=600"})


async def portapapeles_poner(request):
    s = _srv(request)
    if not _permite(request, "permitir_portapapeles"):
        return _error("El PC no comparte su portapapeles.", 403)
    p = _extra(request, "portapapeles")
    d = await _cuerpo(request)
    q = _quien(request)
    origen = "pc" if _local(request) else q.get("nombre", "móvil")
    try:
        if isinstance(d.get("imagen"), str) and d["imagen"]:
            crudo = d["imagen"].split(",", 1)[-1]
            png = base64.b64decode(crudo, validate=True)
            e = await s.en_hilo(p.poner_imagen, png, origen)
        elif isinstance(d.get("texto"), str):
            e = await s.en_hilo(p.poner_texto, d["texto"], origen)
        else:
            return _error("No hay nada que copiar.")
    except (ValueError, binascii.Error) as ex:
        return _error(str(ex) if "grande" in str(ex) else "La imagen no es válida.")
    except Exception as ex:  # noqa: BLE001
        return _error(f"No pude escribir en el portapapeles del PC: {ex}", 500)
    pegado = False
    if d.get("pegar"):
        if not _permite(request, "permitir_control"):
            return _json({"ok": True, "entrada": _con_url(e), "pegado": False,
                          "aviso": "Copiado, pero el PC no deja usar su teclado para pegarlo."})
        pantalla = s.extras.get("pantalla")
        if pantalla:
            pantalla.entrada.poner("portapapeles", {"t": "tecla", "tecla": "v", "mods": ["ctrl"]}, None)
            pegado = True
    if not _local(request):
        s.nucleo.log(f"📋 «{q.get('nombre')}» " + ("pegó" if pegado else "copió") + " algo en el PC.")
    return _json({"ok": True, "entrada": _con_url(e), "pegado": pegado})


# ================================================================================= botones ====
async def botones_lista(request):
    a = _extra(request, "acciones")
    return _json({"botones": a.botones, "catalogo": catalogo()})


async def botones_poner(request):
    a = _extra(request, "acciones")
    d = await _cuerpo(request)
    try:
        return _json({"ok": True, "botones": a.poner_botones(d.get("botones"))})
    except AccionError as e:
        return _error(str(e))


async def botones_restablecer(request):
    return _json({"ok": True, "botones": _extra(request, "acciones").restablecer()})


async def _hacer_accion(request, accion) -> web.Response:
    s = _srv(request)
    a = _extra(request, "acciones")
    try:
        texto = await s.en_hilo(a.ejecutar, accion, _quien(request))
    except AccionError as e:
        return _error(str(e), 409)
    except Exception as e:  # noqa: BLE001
        return _error(f"No se pudo: {e}", 500)
    return _json({"ok": True, "texto": texto, "apagado": a.apagado_pendiente or None})


async def boton_pulsar(request):
    a = _extra(request, "acciones")
    b = a.boton(request.match_info["id"])
    if not b:
        return _error("Ese botón ya no existe.", 404)
    return await _hacer_accion(request, b["accion"])


async def accion(request):
    d = await _cuerpo(request)
    return await _hacer_accion(request, d.get("accion"))


async def volumen_leer(request):
    a = _extra(request, "acciones")
    try:
        v = await _srv(request).en_hilo(a.volumen.leer)
    except Exception:  # noqa: BLE001
        v = None
    return _json({"volumen": v})


async def volumen_poner(request):
    a = _extra(request, "acciones")
    d = await _cuerpo(request)
    nivel = a_entero(d.get("nivel"))
    silencio = d.get("silencio") if isinstance(d.get("silencio"), bool) else None
    try:
        v = await _srv(request).en_hilo(a.volumen.poner, nivel, silencio)
    except Exception as e:  # noqa: BLE001
        return _error(f"No pude cambiar el volumen: {e}", 500)
    if v is None:
        return _error("Este PC no deja cambiar el volumen exacto (usa los botones).", 409)
    return _json({"ok": True, "volumen": v})


# ================================================================================ archivos ====
def _archivos(request):
    if not _permite(request, "permitir_archivos"):
        raise web.HTTPForbidden(text='{"ok": false, "error": "El PC no deja pasar archivos.", "codigo": "permiso"}',
                                content_type="application/json")
    return _extra(request, "archivos")


def _err_archivo(e: ArchivoError) -> web.Response:
    return _error(str(e), e.estado)


async def archivos_raices(request):
    a = _archivos(request)
    raices = await _srv(request).en_hilo(a.raices)
    return _json({"raices": raices, "recibidos": str(a.recibidos()), "todo_el_pc": bool(a.cfg.get("todo_el_pc"))})


async def archivos_listar(request):
    a = _archivos(request)
    try:
        return _json(await _srv(request).en_hilo(a.listar, request.query.get("ruta", "")))
    except ArchivoError as e:
        return _err_archivo(e)
    except OSError as e:
        return _error(f"No pude abrir la carpeta: {e.strerror or e}", 500)


async def _operacion(request, funcion, *campos):
    a = _archivos(request)
    d = await _cuerpo(request)
    try:
        r = await _srv(request).en_hilo(getattr(a, funcion), *[str(d.get(c) or "") for c in campos])
    except ArchivoError as e:
        return _err_archivo(e)
    except OSError as e:
        return _error(f"No se pudo: {e.strerror or e}", 500)
    _srv(request).emitir({"t": "archivos"})
    return _json({"ok": True, **(r or {})})


async def archivos_carpeta(request):
    return await _operacion(request, "crear_carpeta", "dentro", "nombre")


async def archivos_renombrar(request):
    return await _operacion(request, "renombrar", "ruta", "nombre")


async def archivos_borrar(request):
    q = _quien(request)
    resp = await _operacion(request, "borrar", "ruta")
    if resp.status == 200 and q.get("tipo") != "local":
        _srv(request).nucleo.log(f"🗑 «{q.get('nombre')}» mandó un archivo a la Papelera.")
    return resp


async def archivos_abrir(request):
    if not _permite(request, "permitir_control"):
        return _error("El PC no deja abrir cosas desde otros dispositivos.", 403)
    return await _operacion(request, "abrir_en_pc", "ruta")


async def archivos_enlace(request):
    s = _srv(request)
    a = _archivos(request)
    d = await _cuerpo(request)
    q = _quien(request)
    try:
        if d.get("envio"):
            e = a.envio(str(d["envio"]), q)
            if not e:
                return _error("Ese archivo ya no está disponible.", 404)
            ruta = Path(e["ruta"])
        elif d.get("portapapeles"):
            p = s.extras.get("portapapeles")
            x = p.archivo_de(str(d["portapapeles"]), a_entero(d.get("n"), 0) or 0) if p else None
            if not x:
                return _error("Ese archivo ya no está en el portapapeles.", 404)
            if x["carpeta"]:
                return _error("Las carpetas no se pueden descargar (solo archivos).")
            ruta = Path(x["ruta"])
        else:
            ruta = await s.en_hilo(a.ruta_valida, str(d.get("ruta") or ""))
        if not ruta.is_file():
            return _error("Ese archivo ya no existe.", 404)
        ver = bool(d.get("ver")) and ruta.suffix.lower() in INLINE
        return _json({"ok": True, "url": a.enlace(ruta, q, adjunto=not ver), "nombre": ruta.name,
                      "tam": ruta.stat().st_size})
    except ArchivoError as e:
        return _err_archivo(e)


async def archivos_bajar(request):
    """Pública: la llave va en la dirección (vale 10 minutos)."""
    a = _srv(request).extras.get("archivos")
    e = a.usar_enlace(request.match_info["llave"]) if a else None
    if not e:
        return web.Response(status=404, text="Este enlace ha caducado. Vuelve a pedirlo en PilotoPC.",
                            headers={"Cache-Control": "no-store"})
    p = Path(e["ruta"])
    if not p.is_file():
        return web.Response(status=404, text="Ese archivo ya no existe.", headers={"Cache-Control": "no-store"})
    adjunto = e["adjunto"] or p.suffix.lower() not in INLINE
    cab = {"Content-Disposition": f"{'attachment' if adjunto else 'inline'}; filename*=UTF-8''{quote(p.name)}",
           "Cache-Control": "no-store",
           # aunque el archivo sea una página web, aquí no puede ejecutar nada
           "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self' data:; media-src 'self'; style-src 'unsafe-inline'"}
    if adjunto:
        cab["Content-Type"] = "application/octet-stream"
    return web.FileResponse(p, headers=cab)


async def archivos_miniatura(request):
    a = _archivos(request)
    try:
        jpg = await _srv(request).en_hilo(a.miniatura, request.query.get("ruta", ""),
                                          max(64, min(512, a_entero(request.query.get("lado"), 192) or 192)))
    except ArchivoError as e:
        return _err_archivo(e)
    except Exception:  # noqa: BLE001
        return _error("No se pudo hacer la vista previa.", 415)
    return web.Response(body=jpg, content_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


async def subida_empezar(request):
    a = _archivos(request)
    d = await _cuerpo(request)
    try:
        r = await _srv(request).en_hilo(a.empezar_subida, d.get("carpeta") or None, str(d.get("nombre") or ""),
                                        a_entero(d.get("tam"), -1), _quien(request),
                                        str(d["enviar_a"]) if d.get("enviar_a") is not None else None)
    except ArchivoError as e:
        return _err_archivo(e)
    except OSError as e:
        return _error(f"No pude crear el archivo en el PC: {e.strerror or e}", 500)
    return _json({"ok": True, **r})


async def subida_estado(request):
    a = _archivos(request)
    try:
        return _json(a.estado_subida(request.match_info["id"], _quien(request)))
    except ArchivoError as e:
        return _err_archivo(e)


async def subida_trozo(request):
    a = _archivos(request)
    desde = a_entero(request.query.get("desde"), -1)
    if request.content_length is not None and request.content_length > MAX_TROZO:
        return _error("Trozo demasiado grande.", 413)
    datos = await request.read()
    try:
        r = await _srv(request).en_hilo(a.trozo, request.match_info["id"], desde, datos, _quien(request))
    except ArchivoError as e:
        if e.estado == 409:
            try:
                return _json({"ok": False, "error": "desfase", **a.estado_subida(request.match_info["id"], _quien(request))}, 409)
            except ArchivoError as e2:
                return _err_archivo(e2)
        return _err_archivo(e)
    except OSError as e:
        return _error(f"No pude escribir en el disco del PC: {e.strerror or e}", 500)
    return _json({"ok": True, **r})


async def subida_cancelar(request):
    a = _archivos(request)
    try:
        await _srv(request).en_hilo(a.cancelar_subida, request.match_info["id"], _quien(request))
    except ArchivoError:
        pass
    return _json({"ok": True})


async def archivos_enviar(request):
    s = _srv(request)
    a = _archivos(request)
    d = await _cuerpo(request)
    try:
        ruta = await s.en_hilo(a.ruta_valida, str(d.get("ruta") or ""))
        e = await s.en_hilo(a.enviar, ruta, str(d.get("para") or "todos"), _quien(request))
    except ArchivoError as e:
        return _err_archivo(e)
    return _json({"ok": True, "envio": e})


async def archivos_envios(request):
    return _json({"envios": _archivos(request).envios_de(_quien(request))})


async def archivos_envio_quitar(request):
    ok = _archivos(request).quitar_envio(request.match_info["id"], _quien(request))
    return _json({"ok": ok}, 200 if ok else 404)


# ================================================================================== macros ====
async def macros_lista(request):
    m = _extra(request, "macros")
    return _json({"macros": m.todas(), "sonando": m.sonando, "grabando_pc": m.grabador is not None})


async def macro_leer(request):
    m = _extra(request, "macros").buscar(request.match_info["id"])
    if not m:
        return _error("Esa macro ya no existe.", 404)
    return _json({"macro": m})


async def macro_crear(request):
    m = _extra(request, "macros")
    d = await _cuerpo(request)
    try:
        r = m.crear(d.get("nombre"), pasos=d.get("pasos"), grabacion=d.get("grabacion"), quien=_quien(request))
    except MacroError as e:
        return _error(str(e))
    return _json({"ok": True, "macro": r})


async def macro_editar(request):
    m = _extra(request, "macros")
    d = await _cuerpo(request)
    try:
        r = m.editar(request.match_info["id"], {k: d[k] for k in ("nombre", "velocidad", "repeticiones", "pasos") if k in d})
    except MacroError as e:
        return _error(str(e))
    return _json({"ok": True, "macro": r})


async def macro_borrar(request):
    ok = _extra(request, "macros").borrar(request.match_info["id"])
    return _json({"ok": ok}, 200 if ok else 404)


async def macro_reproducir(request):
    m = _extra(request, "macros")
    d = await _cuerpo(request)
    vel = a_float(d.get("velocidad")) if d.get("velocidad") is not None else None
    reps = a_entero(d.get("repeticiones")) if d.get("repeticiones") is not None else None
    error = m.reproducir(request.match_info["id"], _quien(request), vel, reps)
    return _json({"ok": not error, "error": error}, 200 if not error else 409)


async def macros_detener(request):
    m = _extra(request, "macros")
    return _json({"ok": True, "detenida": m.detener() or m.parar_grabacion_pc()})


async def macros_grabar(request):
    if not _local(request):
        return _error("Para grabar en el propio PC, hazlo desde su ventana. Desde aquí, graba en la pantalla remota.", 403)
    error = _extra(request, "macros").grabar_en_pc(cuenta=a_entero((await _cuerpo(request)).get("cuenta"), 3) or 0)
    return _json({"ok": not error, "error": error}, 200 if not error else 409)


async def macros_grabar_parar(request):
    return _json({"ok": _extra(request, "macros").parar_grabacion_pc()})


async def macros_descartar(request):
    _extra(request, "macros").pendientes.pop(request.match_info["id"], None)
    return _json({"ok": True})


# ============================================================================== programas ====
async def programas_lista(request):
    import time
    p = _extra(request, "programador")
    return _json({"programas": p.todos(), "ahora": time.time(), "zona": time.strftime("%Z")})


async def programa_poner(request):
    p = _extra(request, "programador")
    d = await _cuerpo(request)
    try:
        return _json({"ok": True, "programa": p.poner(d.get("programa") if isinstance(d.get("programa"), dict) else d)})
    except ProgramaError as e:
        return _error(str(e))


async def programa_activar(request):
    p = _extra(request, "programador")
    d = await _cuerpo(request)
    try:
        return _json({"ok": True, "programa": p.activar(request.match_info["id"], bool(d.get("activo")))})
    except ProgramaError as e:
        return _error(str(e))


async def programa_borrar(request):
    ok = _extra(request, "programador").borrar(request.match_info["id"])
    return _json({"ok": ok}, 200 if ok else 404)


async def programa_ahora(request):
    p = _extra(request, "programador")
    error = await _srv(request).en_hilo(p.ahora, request.match_info["id"])
    return _json({"ok": not error, "error": error}, 200 if not error else 409)


def registrar(app: web.Application):
    from . import jugador
    jugador.registrar(app)
    r = app.router
    r.add_get("/api/avisos", avisos_lista)
    r.add_delete("/api/avisos", avisos_vaciar)
    r.add_post("/api/avisos/probar", avisos_probar)

    r.add_get("/api/portapapeles", portapapeles_leer)
    r.add_post("/api/portapapeles", portapapeles_poner)
    r.add_get("/api/portapapeles/historial", portapapeles_historial)
    r.add_get("/api/portapapeles/imagen/{id}", portapapeles_imagen)

    r.add_get("/api/botones", botones_lista)
    r.add_put("/api/botones", botones_poner)
    r.add_post("/api/botones/restablecer", botones_restablecer)
    r.add_post("/api/botones/{id}/pulsar", boton_pulsar)
    r.add_post("/api/accion", accion)
    r.add_get("/api/volumen", volumen_leer)
    r.add_post("/api/volumen", volumen_poner)

    r.add_get("/api/archivos", archivos_listar)
    r.add_get("/api/archivos/raices", archivos_raices)
    r.add_post("/api/archivos/carpeta", archivos_carpeta)
    r.add_post("/api/archivos/renombrar", archivos_renombrar)
    r.add_post("/api/archivos/borrar", archivos_borrar)
    r.add_post("/api/archivos/abrir", archivos_abrir)
    r.add_post("/api/archivos/enlace", archivos_enlace)
    r.add_get("/api/archivos/bajar/{llave}/{nombre}", archivos_bajar)
    r.add_get("/api/archivos/miniatura", archivos_miniatura)
    r.add_post("/api/archivos/subida", subida_empezar)
    r.add_get("/api/archivos/subida/{id}", subida_estado)
    r.add_put("/api/archivos/subida/{id}", subida_trozo)
    r.add_delete("/api/archivos/subida/{id}", subida_cancelar)
    r.add_post("/api/archivos/enviar", archivos_enviar)
    r.add_get("/api/archivos/envios", archivos_envios)
    r.add_delete("/api/archivos/envios/{id}", archivos_envio_quitar)

    r.add_get("/api/macros", macros_lista)
    r.add_post("/api/macros", macro_crear)
    r.add_post("/api/macros/detener", macros_detener)
    r.add_post("/api/macros/grabar", macros_grabar)
    r.add_post("/api/macros/grabar/parar", macros_grabar_parar)
    r.add_delete("/api/macros/grabacion/{id}", macros_descartar)
    r.add_get("/api/macros/{id}", macro_leer)
    r.add_patch("/api/macros/{id}", macro_editar)
    r.add_delete("/api/macros/{id}", macro_borrar)
    r.add_post("/api/macros/{id}/reproducir", macro_reproducir)

    r.add_get("/api/programas", programas_lista)
    r.add_put("/api/programas", programa_poner)
    r.add_patch("/api/programas/{id}", programa_activar)
    r.add_delete("/api/programas/{id}", programa_borrar)
    r.add_post("/api/programas/{id}/ahora", programa_ahora)
