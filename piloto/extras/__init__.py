"""Extras de PilotoPC 2.0: avisos, portapapeles, acciones y botones rápidos, archivos, macros, programador y el
modo Jugador de Minecraft.

Cada módulo se cuelga en `servidor.extras[nombre]`; aquí se crean, se enganchan entre sí (p. ej. «tarea
terminada» → aviso al móvil) y se arrancan/paran con el servidor. Si uno falla al crearse, los demás siguen.
"""
from __future__ import annotations

import socket


def crear(servidor):
    from .acciones import Acciones
    from .archivos import Archivos
    from .avisos import Avisos
    from .jugador import Jugador
    from .macros import Macros
    from .portapapeles import Portapapeles
    from .programador import Programador
    log = servidor.nucleo.log
    for clase in (Avisos, Portapapeles, Acciones, Archivos, Macros, Programador, Jugador):
        try:
            clase(servidor)
        except Exception as e:  # noqa: BLE001
            log(f"⚠ {clase.__name__} no está disponible: {e}", "aviso")
    _enganchar(servidor)


def iniciar(servidor):
    for nombre in ("avisos", "portapapeles", "programador"):
        x = servidor.extras.get(nombre)
        if x:
            try:
                x.iniciar()
            except Exception as e:  # noqa: BLE001
                servidor.nucleo.log(f"⚠ No pude arrancar {nombre}: {e}", "aviso")
    avisos = servidor.extras.get("avisos")
    if avisos and servidor.nucleo.cfg.get("avisos", {}).get("encendido"):
        avisos.nuevo("pc", f"{socket.gethostname()} está encendido", "PilotoPC está en marcha y listo.", nivel="ok")


def detener(servidor):
    for nombre in ("jugador", "programador", "portapapeles", "avisos", "macros"):
        x = servidor.extras.get(nombre)
        if x:
            try:
                x.detener()
            except Exception:  # noqa: BLE001
                pass


def _enganchar(s):
    avisos = s.extras.get("avisos")
    if not avisos:
        return

    def al_evento(ev: dict):
        if ev.get("t") != "fin_tarea" or ev.get("detenido"):
            return
        ok = bool(ev.get("ok"))
        titulo = ("Tarea terminada" if ok else "La tarea no se completó")
        if str(ev.get("origen", "")).startswith("programada:"):
            titulo += " (programada)"
        avisos.nuevo("tarea", titulo, ev.get("resumen") or ev.get("instruccion") or "",
                     nivel="ok" if ok else "aviso", silencioso=True, archivo=ev.get("archivo"))

    def al_seguridad(ev: dict):
        tipo = ev.get("tipo")
        if tipo == "vinculado":
            avisos.nuevo("seguridad", "Nuevo dispositivo vinculado", ev.get("texto", ""), nivel="info")
        elif tipo == "bloqueo":
            avisos.nuevo("seguridad", "Intentos de entrar bloqueados", ev.get("texto", ""), nivel="error")

    def al_cambiar_viendo(q: dict, empieza: bool):
        if empieza and q.get("tipo") == "navegador":
            avisos.nuevo("seguridad", "Están viendo tu PC", f"«{q.get('nombre')}» está viendo la pantalla del PC.",
                         nivel="aviso")

    s.nucleo.oyentes_evento.append(al_evento)
    s.seguridad.oyentes.append(al_seguridad)
    s.extras.setdefault("al_cambiar_viendo", []).append(al_cambiar_viendo)
