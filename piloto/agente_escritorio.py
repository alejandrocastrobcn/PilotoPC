"""Agente de escritorio: mira la pantalla (captura) y usa ratón y teclado."""
from __future__ import annotations

import os
import subprocess
import sys
import webbrowser

from PIL import Image, ImageDraw

from .agente_base import AgenteBase
from .config import CARPETA_REGISTROS
from .control import Control, titulo_ventana_activa
from .llm import modo_coordenadas
from .util import a_entero, a_float, abrir_mss, ahora_archivo

ACCIONES = ["click", "mover", "arrastrar", "escribir", "tecla", "mantener_tecla", "mantener_click", "mirar",
            "scroll", "esperar", "abrir", "anotar", "terminar", "fallar"]

ESQUEMA = {
    "type": "object",
    "properties": {
        "pensamiento": {"type": "string"},
        "accion": {"type": "string", "enum": ACCIONES},
        "x": {"type": "integer"}, "y": {"type": "integer"},
        "x2": {"type": "integer"}, "y2": {"type": "integer"},
        "boton": {"type": "string", "enum": ["izquierdo", "derecho", "medio"]},
        "veces": {"type": "integer"},
        "texto": {"type": "string"},
        "teclas": {"type": "string"},
        "cantidad": {"type": "integer"},
        "segundos": {"type": "number"},
        "dx": {"type": "integer"}, "dy": {"type": "integer"},
        "resultado": {"type": "string"},
    },
    "required": ["pensamiento", "accion"],
}

SISTEMA = """Eres PilotoPC, un agente que controla un ordenador {so} con ratón y teclado para cumplir la tarea del usuario.
En cada paso recibes una CAPTURA DE PANTALLA actual y eliges UNA acción. Después verás otra captura con el resultado.

{coordenadas}
El punto rojo con borde blanco de la captura marca dónde está ahora el puntero del ratón.

Responde SOLO con un objeto JSON con "pensamiento" (breve: qué ves y por qué haces la acción) y "accion" con sus parámetros:
- click: {{"x","y","boton":"izquierdo|derecho|medio","veces":1|2}}  (veces=2 para doble clic)
- mover: {{"x","y"}}
- arrastrar: {{"x","y","x2","y2"}}
- escribir: {{"texto"}}  (escribe donde esté el foco; haz click antes en el campo si hace falta; "\\n" = Intro)
- tecla: {{"teclas"}}  ej. "enter", "ctrl+l", "alt+tab", "win", "ctrl+shift+esc", "esc"
- mantener_tecla: {{"teclas","segundos"}}  (mantiene pulsado, ej. "w" 2 s para avanzar en un juego)
- mantener_click: {{"boton","segundos"}}  (mantiene pulsado el botón del ratón)
- mirar: {{"dx","dy"}}  (mueve el ratón de forma relativa en píxeles; sirve para girar la cámara en juegos)
- scroll: {{"cantidad","x","y"}}  (cantidad positiva = arriba, negativa = abajo; x,y opcionales)
- esperar: {{"segundos"}}
- abrir: {{"texto"}}  (abre un programa, archivo o URL directamente, ej. "notepad", "https://youtube.com")
- anotar: {{"texto"}}  (guarda un dato que el usuario quiere obtener)
- terminar: {{"resultado"}}  (cuando la tarea esté COMPLETA; resume lo hecho y los datos pedidos)
- fallar: {{"resultado"}}  (si es imposible; explica por qué)

Consejos:
- Una sola acción por paso. Comprueba en la captura siguiente que funcionó antes de seguir.
- Apunta al CENTRO del elemento. Si un click no hace efecto, prueba otra forma (teclado, doble clic, esperar a que cargue).
- Para abrir webs es más fiable "abrir" con la URL, o ctrl+l en el navegador y escribir la dirección.
- No cierres ni toques la ventana de PilotoPC. No hagas compras, pagos ni borres cosas salvo que la tarea lo pida explícitamente.
{extra}"""

EXTRA_JUEGO = """
Estás en MODO JUEGO: las teclas se envían como en un teclado real y "mirar" gira la cámara.
"""

EXTRA_MINECRAFT = """
ESTÁS JUGANDO A MINECRAFT (Java) con el personaje del usuario. Controles:
- w/a/s/d moverse (usa mantener_tecla con segundos), space saltar, shift agacharse, ctrl correr (ctrl+w),
- mirar {"dx","dy"} gira la cámara: dx≈600 son unos 90° (depende de la sensibilidad), dy positivo = mirar abajo,
- mantener_click izquierdo = picar/romper o atacar; click derecho = colocar bloque / usar,
- teclas "1".."9" eligen el hueco de la barra rápida, "e" abre el inventario, "esc" cierra menús, "t" abre el chat,
- el centro de la pantalla (cruz) es a donde apuntas: gira la cámara hasta que el objetivo esté en el centro.
Avanza poco a poco y comprueba siempre la captura.
"""


class AgenteEscritorio(AgenteBase):
    nombre = "escritorio"
    usa_vision = True

    def __init__(self, *a, minecraft: bool = False, **k):
        super().__init__(*a, **k)
        self.ce = self.cfg["escritorio"]
        self.minecraft = minecraft
        self.max_pasos_defecto = int(self.ce.get("max_pasos", 40))
        self.coords = modo_coordenadas(self.cfg["llm"])
        self.monitor = None
        self.img_w = self.img_h = 1
        self.n_captura = 0
        self.carpeta_capturas = None

    def preparar(self):
        self.sct = abrir_mss()
        idx = int(self.ce.get("monitor", 1))
        monitores = self.sct.monitors
        if idx < 1 or idx >= len(monitores):
            idx = 1 if len(monitores) > 1 else 0
        self.monitor = monitores[idx]
        juego = bool(self.ce.get("modo_juego")) or self.minecraft
        self.control = Control(juego=juego, simular=self.simular, log=self.log)
        if self.ce.get("guardar_capturas"):
            self.carpeta_capturas = CARPETA_REGISTROS / "capturas" / ahora_archivo()
            self.carpeta_capturas.mkdir(parents=True, exist_ok=True)
        self.log(f"🖥 Monitor {idx}: {self.monitor['width']}x{self.monitor['height']} · coordenadas: {self.coords}"
                 + (" · MODO JUEGO" if juego else ""))
        self.esperar(1.0)  # deja tiempo a que se minimice la ventana

    def cerrar(self):
        try:
            self.control.soltar_todo()
        except Exception:
            pass
        try:
            self.sct.close()
        except Exception:
            pass

    # ---------------------------------------------------------------------
    def prompt_sistema(self) -> str:
        if self.coords == "norm1000":
            c = ("COORDENADAS: x e y están NORMALIZADAS de 0 a 1000 sobre la captura "
                 "(0,0 = esquina superior izquierda; 1000,1000 = esquina inferior derecha), sea cual sea su tamaño.")
        else:
            c = (f"COORDENADAS: x e y son PÍXELES de la captura, que mide {self.img_w}x{self.img_h} "
                 f"(0,0 = esquina superior izquierda).")
        extra = EXTRA_MINECRAFT if self.minecraft else (EXTRA_JUEGO if self.ce.get("modo_juego") else "")
        so = "Windows" if sys.platform.startswith("win") else ("macOS" if sys.platform == "darwin" else "Linux")
        return SISTEMA.format(so=so, coordenadas=c, extra=extra)

    def esquema(self) -> dict:
        return ESQUEMA

    def capturar(self) -> Image.Image:
        shot = self.sct.grab(self.monitor)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        ancho = int(self.ce.get("ancho_captura", 1280))
        if img.width > ancho:
            alto = round(img.height * ancho / img.width)
            img = img.resize((ancho, alto), Image.LANCZOS)
        return img

    def observar(self):
        img = self.capturar()
        self.img_w, self.img_h = img.size
        dibujo = ImageDraw.Draw(img)
        if self.ce.get("cuadricula"):
            self._dibujar_cuadricula(dibujo)
        pos = self.control.posicion() if not self.simular else None
        if pos:
            px = (pos[0] - self.monitor["left"]) * self.img_w / self.monitor["width"]
            py = (pos[1] - self.monitor["top"]) * self.img_h / self.monitor["height"]
            if 0 <= px < self.img_w and 0 <= py < self.img_h:
                dibujo.ellipse([px - 6, py - 6, px + 6, py + 6], fill=(255, 0, 0), outline=(255, 255, 255), width=2)
        if self.carpeta_capturas:
            self.n_captura += 1
            img.save(self.carpeta_capturas / f"{self.n_captura:03d}.jpg", quality=80)
        try:
            ventana = titulo_ventana_activa()
        except Exception:
            ventana = ""
        texto = f"Captura de {self.img_w}x{self.img_h} píxeles."
        if ventana:
            texto += f" Ventana activa: «{ventana}»."
        if pos:
            texto += f" Puntero en {self._a_modelo(*pos)}."
        return texto, [img]

    def _dibujar_cuadricula(self, d: ImageDraw.ImageDraw):
        for i in range(1, 10):
            x = self.img_w * i / 10
            y = self.img_h * i / 10
            d.line([(x, 0), (x, self.img_h)], fill=(255, 0, 255), width=1)
            d.line([(0, y), (self.img_w, y)], fill=(255, 0, 255), width=1)
            vx = i * 100 if self.coords == "norm1000" else round(x)
            vy = i * 100 if self.coords == "norm1000" else round(y)
            d.text((x + 2, 2), str(vx), fill=(255, 0, 255))
            d.text((2, y + 2), str(vy), fill=(255, 0, 255))

    # ------------------------------------------------- coordenadas ----
    def _a_pantalla(self, x, y):
        x, y = a_entero(x), a_entero(y)
        if x is None or y is None:
            return None, None
        m = self.monitor
        if self.coords == "norm1000":
            fx, fy = x / 1000 * m["width"], y / 1000 * m["height"]
        else:
            fx, fy = x * m["width"] / self.img_w, y * m["height"] / self.img_h
        fx = min(max(fx, 1), m["width"] - 2)   # evita las esquinas (parada de emergencia)
        fy = min(max(fy, 1), m["height"] - 2)
        return int(m["left"] + fx), int(m["top"] + fy)

    def _a_modelo(self, px, py):
        m = self.monitor
        rx, ry = (px - m["left"]) / m["width"], (py - m["top"]) / m["height"]
        if self.coords == "norm1000":
            return f"x={round(rx * 1000)}, y={round(ry * 1000)}"
        return f"x={round(rx * self.img_w)}, y={round(ry * self.img_h)}"

    # ----------------------------------------------------- acciones ----
    def ejecutar_accion(self, accion: str, d: dict) -> str:
        c = self.control
        retardo = float(self.ce.get("retardo", 0.8))
        if accion == "click":
            x, y = self._a_pantalla(d.get("x"), d.get("y"))
            c.click(x, y, d.get("boton") or "izquierdo", a_entero(d.get("veces"), 1))
        elif accion == "mover":
            x, y = self._a_pantalla(d.get("x"), d.get("y"))
            if x is None:
                raise ValueError("faltan x,y")
            c.mover(x, y)
        elif accion == "arrastrar":
            x, y = self._a_pantalla(d.get("x"), d.get("y"))
            x2, y2 = self._a_pantalla(d.get("x2"), d.get("y2"))
            if None in (x, y, x2, y2):
                raise ValueError("faltan coordenadas")
            c.arrastrar(x, y, x2, y2)
        elif accion == "escribir":
            texto = str(d.get("texto") or "")
            if not texto:
                raise ValueError("falta 'texto'")
            c.escribir(texto)
        elif accion == "tecla":
            c.teclas(str(d.get("teclas") or d.get("texto") or ""))
        elif accion == "mantener_tecla":
            seg = min(a_float(d.get("segundos"), 1.0), 15.0)
            c.mantener_tecla(str(d.get("teclas") or d.get("texto") or ""), seg, self.esperar)
        elif accion == "mantener_click":
            seg = min(a_float(d.get("segundos"), 1.0), 15.0)
            c.mantener_click(d.get("boton") or "izquierdo", seg, self.esperar)
        elif accion == "mirar":
            c.mirar(a_entero(d.get("dx"), 0), a_entero(d.get("dy"), 0))
        elif accion == "scroll":
            x, y = self._a_pantalla(d.get("x"), d.get("y"))
            c.scroll(a_entero(d.get("cantidad"), -3), x, y)
        elif accion == "esperar":
            self.esperar(min(a_float(d.get("segundos"), 2.0), 60.0))
            return "esperado"
        elif accion == "abrir":
            self._abrir(str(d.get("texto") or d.get("resultado") or "").strip())
            retardo = max(retardo, 2.0)
        else:
            raise ValueError(f"acción desconocida '{accion}'. Usa una de: {', '.join(ACCIONES)}")
        self.esperar(retardo)
        return "hecho"

    def _abrir(self, objetivo: str):
        if not objetivo:
            raise ValueError("falta 'texto' con lo que hay que abrir")
        if self.simular:
            return
        if objetivo.startswith(("http://", "https://", "www.")):
            webbrowser.open(objetivo if "://" in objetivo else "https://" + objetivo)
        elif sys.platform.startswith("win"):
            try:
                os.startfile(objetivo)  # type: ignore[attr-defined]
            except OSError:
                subprocess.Popen(f'start "" "{objetivo}"', shell=True)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-a", objetivo])
        else:
            subprocess.Popen([objetivo], start_new_session=True)
