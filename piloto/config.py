"""Configuración persistente (config.json junto a la app)."""
from __future__ import annotations

import copy
import json
import secrets
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVO_CONFIG = RAIZ / "config.json"
CARPETA_RESULTADOS = RAIZ / "resultados"
CARPETA_REGISTROS = RAIZ / "registros"
CARPETA_PERFIL = RAIZ / "perfil_navegador"
CARPETA_BOT = RAIZ / "minecraft_bot"
CARPETA_DATOS = RAIZ / "datos"          # 2.0: dispositivos vinculados, macros, programadas… (se conserva)
CARPETA_RECIBIDOS = Path.home() / "Downloads" / "PilotoPC"   # archivos que envías desde el móvil

PREDETERMINADA = {
    "llm": {
        # "ollama" (recomendado) u "openai" (cualquier servidor compatible:
        # LM Studio, llama.cpp server, vLLM, Jan, KoboldCpp...)
        "backend": "ollama",
        "url": "http://localhost:11434",
        "modelo": "qwen3-vl:8b",      # con visión: imprescindible para el modo escritorio
        "modelo_texto": "",           # opcional, más rápido para navegador/Minecraft ("" = el mismo)
        "api_key": "",
        "temperatura": 0.2,
        "contexto": 16384,
        "tiempo_max": 300,            # segundos máximos por respuesta
        "pensar": False,              # modelos "thinking": pensar antes de responder (más lento)
        "motor_integrado": True,      # Ollama trabaja escondido dentro de PilotoPC (sin icono ni ventana)
        "coordenadas": "auto",        # auto | pixel | norm1000
    },
    "escritorio": {
        "monitor": 1,                 # 1 = monitor principal
        "ancho_captura": 1280,        # la captura se reduce a este ancho antes de enviarla
        "retardo": 0.8,               # espera tras cada acción (s)
        "cuadricula": False,          # dibujar cuadrícula con coordenadas (ayuda a modelos flojos)
        "guardar_capturas": False,    # guarda lo que ve el modelo en registros/capturas
        "minimizar_ventana": True,
        "modo_juego": False,          # teclas por scancode y ratón relativo (para juegos)
        "max_pasos": 40,
    },
    "navegador": {
        "canal": "chromium",          # chromium | chrome | msedge
        "ruta_ejecutable": "",
        "oculto": False,
        "cerrar_cookies": True,       # cerrar solos los avisos de cookies (elige «Rechazar todo» si existe)
        "perfil_persistente": True,   # mantiene cookies y sesiones iniciadas
        "usar_captura": False,        # enviar también captura con etiquetas al modelo
        "url_inicial": "",
        "mantener_abierto": False,     # dejar el navegador abierto al terminar (hasta pulsar Detener)
        "max_pasos": 40,
    },
    "minecraft": {
        "submodo": "bot",             # bot | pantalla
        "host": "localhost",
        "puerto": 25565,
        "usuario": "PilotoBot",
        "auth": "offline",            # offline | microsoft
        "version": "auto",
        "puerto_puente": 3001,
        "dueno": "",                  # tu nombre en el juego (solo obedece a ese jugador)
        "prefijo": "bot",             # en el chat: "bot trae 10 troncos"
        "escuchar_chat": True,
        "reconectar": True,
        "max_pasos": 40,
    },
    "jugador": {                      # modo Jugador: el bot juega solo a Bedwars
        "servidor": "propio",         # propio | hypixel | universocraft
        "host": "localhost",          # solo para «propio»
        "puerto": 25565,
        "version": "auto",
        "usuario": "PilotoBot",       # usa una cuenta aparte: en servidores públicos te la pueden banear
        "auth": "offline",            # offline (no premium) | microsoft (premium; Hypixel siempre)
        "modalidad": "solo",          # solo | dobles | trios | cuartetos
        "estilo": "adaptativo",       # adaptativo (aprende cuál gana más) | agresivo | equilibrado | defensivo
        "puente": "auto",             # auto (según el estilo) | god | rapido | seguro
        "partidas": 0,                # 0 = sin parar
        "dueno": "",                  # tu nombre en el juego: le puedes dar órdenes por el chat y meterlo en tu party
        "party": False,               # esperar a que le invites a tu party en vez de entrar solo
        "puerto_puente": 3002,
    },
    "remoto": {
        "activo": False,              # permitir conectarse desde el móvil / otros dispositivos
        "puerto": 8765,
        "pin": "",                    # se genera solo la primera vez (2.º factor en navegadores de otros PC)
        "permitir_captura": True,     # dejar ver la pantalla del PC
        "permitir_control": True,     # dejar usar ratón y teclado del PC desde el móvil
        "permitir_archivos": True,    # dejar ver, bajar y subir archivos desde otros dispositivos
        "permitir_portapapeles": True,  # dejar leer y escribir el portapapeles del PC
        "tunel": True,                # acceso desde cualquier red (túnel integrado)
        "aviso_en_pc": True,          # aviso discreto en el PC mientras alguien lo ve o lo controla
        "ntfy": "https://ntfy.sh",    # «cita» cifrada: dónde publica el PC la dirección del túnel
        "lanzador": "",               # página para entrar desde otro ordenador ("" = la de GitHub Pages)
    },
    "pantalla": {
        "calidad": "auto",            # auto | alta | media | baja
        "fps": 30,                    # máximo de imágenes por segundo
        "codec": "auto",              # auto | h264 | vp8 | jpeg
        "sonido": True,               # permitir oír el sonido del PC (solo suena si el móvil activa el altavoz)
    },
    "avisos": {
        "activo": True,               # avisos en el móvil aunque la app esté cerrada (cifrados, por ntfy)
        "tareas": True,               # al terminar (o fallar) una tarea de la IA
        "seguridad": True,            # dispositivo nuevo, intentos bloqueados, alguien viendo la pantalla
        "programadas": True,          # una tarea programada que no se pudo hacer
        "minecraft": True,            # el bot de Minecraft: victoria/derrota, ban, código de Microsoft, se ha parado
        "encendido": False,           # «tu PC está encendido» al arrancar PilotoPC
    },
    "portapapeles": {
        "compartir": True,            # lo que copias en el PC aparece en el móvil
    },
    "archivos": {
        "carpeta_recibidos": "",      # dónde se guarda lo que envías desde el móvil ("" = Descargas › PilotoPC)
        "todo_el_pc": False,          # dejar navegar por los discos enteros (solo se activa desde el PC)
    },
    "actualizaciones": {
        "repo": "alejandrocastrobcn/PilotoPC",  # repositorio de GitHub de donde se actualiza
        "rama": "main",
        "automaticas": True,          # instalar solas las versiones nuevas
        "cada_minutos": 30,           # mientras está abierta, cada cuánto mira si hay versión nueva
    },
    "general": {
        "tecla_parar": "f12",
        "tema": "dark",
        "iniciar_con_windows": True,  # abrir PilotoPC (minimizado) al encender el PC
        "cerrar_a_bandeja": True,     # la X esconde la ventana; PilotoPC sigue junto al reloj
    },
}


def _fusionar(base: dict, extra: dict) -> dict:
    res = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(res.get(k), dict):
            res[k] = _fusionar(res[k], v)
        else:
            res[k] = v
    return res


def cargar() -> dict:
    datos = {}
    if ARCHIVO_CONFIG.exists():
        try:
            datos = json.loads(ARCHIVO_CONFIG.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            datos = {}
    cfg = _fusionar(PREDETERMINADA, datos)
    if not cfg["remoto"].get("pin"):
        cfg["remoto"]["pin"] = f"{secrets.randbelow(10**6):06d}"
        guardar(cfg)
    return cfg


def guardar(cfg: dict) -> None:
    try:
        ARCHIVO_CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def asegurar_carpetas() -> None:
    for c in (CARPETA_RESULTADOS, CARPETA_REGISTROS, CARPETA_DATOS):
        c.mkdir(parents=True, exist_ok=True)
