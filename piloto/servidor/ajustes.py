"""Ajustes que la interfaz puede leer y cambiar, con su tipo y límites (lista blanca).

Cualquier otro campo de config.json no se puede tocar desde fuera. Lo marcado como «solo_local» solo se
puede cambiar desde la ventana del propio PC (p. ej. de dónde se descargan las actualizaciones).
"""
from __future__ import annotations

OCULTO = "••••••••"

# tipo: "bool" | "texto" | "secreto" | "servidor" (https://…) | "servidor_o_vacio" | "carpeta" (ruta completa o "")
#       | ("opcion", [...]) | ("entero", min, max) | ("real", min, max)
AJUSTES: dict[str, dict] = {
    "llm": {
        "backend": ("opcion", ["ollama", "openai"]),
        "url": "texto",
        "modelo": "texto",
        "modelo_texto": "texto",
        "api_key": "secreto",
        "temperatura": ("real", 0.0, 2.0),
        "contexto": ("entero", 2048, 262144),
        "tiempo_max": ("entero", 30, 3600),
        "pensar": "bool",
        "coordenadas": ("opcion", ["auto", "norm1000", "pixel"]),
        "motor_integrado": "bool",
    },
    "escritorio": {
        "monitor": ("entero", 1, 8),
        "ancho_captura": ("entero", 640, 3840),
        "retardo": ("real", 0.0, 10.0),
        "cuadricula": "bool",
        "guardar_capturas": "bool",
        "minimizar_ventana": "bool",
        "modo_juego": "bool",
        "max_pasos": ("entero", 1, 500),
    },
    "navegador": {
        "canal": ("opcion", ["chromium", "chrome", "msedge"]),
        "oculto": "bool",
        "cerrar_cookies": "bool",
        "perfil_persistente": "bool",
        "usar_captura": "bool",
        "url_inicial": "texto",
        "mantener_abierto": "bool",
        "max_pasos": ("entero", 1, 500),
    },
    "minecraft": {
        "submodo": ("opcion", ["bot", "pantalla"]),
        "host": "texto",
        "puerto": ("entero", 1, 65535),
        "usuario": "texto",
        "auth": ("opcion", ["offline", "microsoft"]),
        "version": "texto",
        "dueno": "texto",
        "prefijo": "texto",
        "escuchar_chat": "bool",
        "reconectar": "bool",
        "max_pasos": ("entero", 1, 500),
    },
    "jugador": {
        "servidor": ("opcion", ["propio", "hypixel", "universocraft"]),
        "host": "texto",
        "puerto": ("entero", 1, 65535),
        "version": "texto",
        "usuario": "texto",
        "auth": ("opcion", ["offline", "microsoft"]),
        "modalidad": ("opcion", ["solo", "dobles", "trios", "cuartetos"]),
        "estilo": ("opcion", ["adaptativo", "agresivo", "equilibrado", "defensivo"]),
        "puente": ("opcion", ["auto", "god", "rapido", "seguro"]),
        "partidas": ("entero", 0, 1000),
        "dueno": "texto",
        "party": "bool",
    },
    "remoto": {
        "activo": "bool",
        "permitir_captura": "bool",
        "permitir_control": "bool",
        "permitir_archivos": "bool",
        "permitir_portapapeles": "bool",
        "tunel": "bool",
        "aviso_en_pc": "bool",
        "puerto": ("entero", 1024, 65535),
        "ntfy": "servidor",
        "lanzador": "servidor_o_vacio",
    },
    "pantalla": {
        "calidad": ("opcion", ["auto", "alta", "media", "baja"]),
        "fps": ("entero", 5, 60),
        "codec": ("opcion", ["auto", "h264", "vp8", "jpeg"]),
        "sonido": "bool",
    },
    "avisos": {
        "activo": "bool",
        "tareas": "bool",
        "seguridad": "bool",
        "programadas": "bool",
        "minecraft": "bool",
        "encendido": "bool",
    },
    "portapapeles": {
        "compartir": "bool",
    },
    "archivos": {
        "carpeta_recibidos": "carpeta",
        "todo_el_pc": "bool",
    },
    "actualizaciones": {
        "automaticas": "bool",
        "cada_minutos": ("entero", 5, 1440),
        "repo": "texto",
        "rama": "texto",
    },
    "general": {
        "tecla_parar": "texto",
        "iniciar_con_windows": "bool",
        "cerrar_a_bandeja": "bool",
    },
}

SOLO_LOCAL = {("actualizaciones", "repo"), ("actualizaciones", "rama"), ("remoto", "puerto"), ("llm", "url"),
              ("llm", "backend"), ("remoto", "ntfy"), ("remoto", "lanzador"), ("archivos", "carpeta_recibidos")}
# desde otros dispositivos se pueden APAGAR, pero encenderlos solo desde el propio PC
ENCENDER_SOLO_LOCAL = {("archivos", "todo_el_pc")}


def leer(cfg: dict) -> dict:
    """Valores actuales (los secretos, ocultos)."""
    res = {}
    for seccion, campos in AJUSTES.items():
        res[seccion] = {}
        for clave, tipo in campos.items():
            v = cfg.get(seccion, {}).get(clave)
            if tipo == "secreto":
                v = OCULTO if v else ""
            res[seccion][clave] = v
    return res


def _convertir(tipo, v):
    if tipo == "bool":
        if isinstance(v, bool):
            return v
        if str(v).lower() in ("1", "true", "si", "sí", "on"):
            return True
        if str(v).lower() in ("0", "false", "no", "off", ""):
            return False
        raise ValueError("debe ser sí o no")
    if tipo in ("texto", "secreto"):
        if not isinstance(v, (str, int, float)):
            raise ValueError("debe ser texto")
        v = str(v).strip()
        if len(v) > 500:
            raise ValueError("demasiado largo")
        return v
    if tipo == "carpeta":
        from pathlib import Path
        v = str(v or "").strip()
        if v and (not Path(v).is_absolute() or len(v) > 400 or "\x00" in v):
            raise ValueError("debe ser una carpeta completa (p. ej. D:\\Recibidos)")
        return v
    if tipo in ("servidor", "servidor_o_vacio"):
        from ..cita import servidor_valido
        v = str(v or "").strip()
        if not v and tipo == "servidor_o_vacio":
            return ""
        base = v.split("/", 3)
        if not servidor_valido("/".join(base[:3])) or len(v) > 300 or any(c in v for c in " \"'<>"):
            raise ValueError("debe ser una dirección https://…")
        return v.rstrip("/") if tipo == "servidor" else v
    nombre = tipo[0]
    if nombre == "opcion":
        if v not in tipo[1]:
            raise ValueError(f"debe ser una de: {', '.join(tipo[1])}")
        return v
    if nombre in ("entero", "real"):
        try:
            n = float(str(v).replace(",", "."))
        except ValueError:
            raise ValueError("debe ser un número") from None
        if n != n or not tipo[1] <= n <= tipo[2]:
            raise ValueError(f"debe estar entre {tipo[1]} y {tipo[2]}")
        return int(n) if nombre == "entero" else round(n, 3)
    raise ValueError("tipo desconocido")


def validar(cambios: dict, local: bool) -> tuple[dict, dict]:
    """Devuelve (cambios_limpios, errores). Los secretos con el valor oculto se ignoran (no cambian)."""
    limpios: dict = {}
    errores: dict = {}
    if not isinstance(cambios, dict):
        return {}, {"_": "formato no válido"}
    for seccion, campos in cambios.items():
        if seccion not in AJUSTES or not isinstance(campos, dict):
            errores[seccion] = "sección desconocida"
            continue
        for clave, v in campos.items():
            tipo = AJUSTES[seccion].get(clave)
            if tipo is None:
                errores[f"{seccion}.{clave}"] = "ajuste desconocido"
                continue
            if (seccion, clave) in SOLO_LOCAL and not local:
                errores[f"{seccion}.{clave}"] = "solo se puede cambiar desde el propio PC"
                continue
            if (seccion, clave) in ENCENDER_SOLO_LOCAL and not local and v not in (False, "false", 0, "0"):
                errores[f"{seccion}.{clave}"] = "solo se puede encender desde el propio PC"
                continue
            if tipo == "secreto" and v == OCULTO:
                continue
            try:
                limpios.setdefault(seccion, {})[clave] = _convertir(tipo, v)
            except ValueError as e:
                errores[f"{seccion}.{clave}"] = str(e)
    return limpios, errores
