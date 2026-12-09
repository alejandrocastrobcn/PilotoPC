"""PilotoPC 2.0 · la app de escritorio: una sola ventana y un icono junto al reloj.

Todo va dentro de PilotoPC: el servidor (la interfaz y el control desde el móvil), el motor de IA (Ollama,
escondido), el túnel para entrar desde cualquier red y las actualizaciones. La ventana muestra la misma
interfaz que el móvil, con WebView2 (pywebview). Si en este PC no funcionara, se usa Edge en modo app y,
como último recurso, el navegador normal.

Cerrar la ventana (X) no apaga PilotoPC: sigue junto al reloj para que el móvil pueda usarlo. «Salir»
en el menú del icono lo apaga todo (también el motor de IA, para liberar la gráfica).
"""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from . import VERSION
from .config import CARPETA_DATOS, RAIZ

ES_WINDOWS = sys.platform.startswith("win")
TITULO = "PilotoPC"
FONDO = "#0b0d12"                 # el mismo negro que la interfaz: sin destello blanco al abrir
CARPETA_WEB = RAIZ / "piloto" / "web"
ARCHIVO_VENTANA = CARPETA_DATOS / "ventana.json"   # tamaño/posición y avisos ya mostrados


def _leer_json(ruta: Path) -> dict:
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar_json(ruta: Path, datos: dict):
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, ruta)
    except OSError:
        pass


def _icono(ext: str) -> str | None:
    p = CARPETA_WEB / f"icono.{ext}"
    return str(p) if p.exists() else None


# ------------------------------------------------------------------------------- Windows ----
def _barra_oscura(hwnd: int):
    """Barra de título oscura y del mismo color que la app (Windows 11; en Windows 10, solo oscura)."""
    if not ES_WINDOWS or not hwnd:
        return
    try:
        dwm = ctypes.windll.dwmapi
        for atributo, valor in ((20, 1),            # DWMWA_USE_IMMERSIVE_DARK_MODE
                                (35, 0x00120D0B),   # DWMWA_CAPTION_COLOR   = #0b0d12 (0x00BBGGRR)
                                (36, 0x00EEE8E6),   # DWMWA_TEXT_COLOR      = #e6e8ee
                                (34, 0x00261F1C)):  # DWMWA_BORDER_COLOR    = #1c1f26
            v = ctypes.c_int(valor)
            dwm.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:  # noqa: BLE001
        pass


def _ventanas_del_proceso(pid: int) -> list[int]:
    """Ventanas visibles de un proceso (para traer al frente la de Edge en modo app)."""
    if not ES_WINDOWS:
        return []
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    encontradas: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cada(hwnd, _):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            encontradas.append(hwnd)
        return True

    user32.EnumWindows(cada, 0)
    return encontradas


def _al_frente(hwnd: int):
    if not ES_WINDOWS or not hwnd:
        return
    user32 = ctypes.windll.user32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)        # SW_RESTORE
    user32.ShowWindow(hwnd, 5)            # SW_SHOW
    user32.SetForegroundWindow(hwnd)


def _preguntar(texto: str) -> bool:
    """Pregunta Sí/No con un cuadro de Windows (en otros sistemas responde que sí)."""
    if not ES_WINDOWS:
        return True
    MB_YESNO, MB_ICONQUESTION, MB_TOPMOST, IDYES = 0x4, 0x20, 0x40000, 6
    return ctypes.windll.user32.MessageBoxW(None, texto, TITULO, MB_YESNO | MB_ICONQUESTION | MB_TOPMOST) == IDYES


def _avisar_error(texto: str):
    if ES_WINDOWS:
        ctypes.windll.user32.MessageBoxW(None, texto, TITULO, 0x10 | 0x40000)   # MB_ICONERROR | MB_TOPMOST
    else:
        print(texto, file=sys.stderr)


# ------------------------------------------------------------------------------ ventanas ----
class _Ventana:
    """Lo que la app necesita de la ventana, sea cual sea la forma de mostrarla."""
    nombre = ""

    def bucle(self, al_empezar):        # bloquea el hilo principal hasta que se cierre la app
        raise NotImplementedError

    def mostrar(self):
        raise NotImplementedError

    def ocultar(self):
        pass

    def minimizar(self):
        pass

    def restaurar(self):
        self.mostrar()

    def visible(self) -> bool:
        return False

    def ir_a(self, url: str):
        pass

    def cerrar(self):
        pass


class VentanaWebView(_Ventana):
    """La ventana normal: WebView2 (el motor de Edge) dentro de una ventana propia de PilotoPC."""
    nombre = "webview"

    def __init__(self, app: "App", url: str, oculta: bool):
        import webview  # noqa: PLC0415 — falla aquí si no está: se usa el plan B
        self.webview = webview
        self.app = app
        self._oculta = oculta
        self._minimizada = False
        self._mostrada_en = 0.0
        self._listo = threading.Event()
        g = app.preferencias.get("ventana", {})
        ancho, alto, x, y = self._medidas(g)
        self.w = webview.create_window(
            TITULO, url, width=ancho, height=alto, x=x, y=y, min_size=(880, 600), hidden=oculta,
            background_color=FONDO, text_select=True, maximized=bool(g.get("maximizada")) and not oculta)
        ev = self.w.events
        ev.closing += self._al_cerrar
        ev.shown += self._al_mostrarse
        ev.minimized += self._al_minimizarse
        ev.restored += lambda: setattr(self, "_minimizada", False)
        ev.maximized += lambda: setattr(self, "_minimizada", False)

    def _medidas(self, g: dict):
        ancho, alto = int(g.get("ancho") or 1240), int(g.get("alto") or 820)
        x, y = g.get("x"), g.get("y")
        try:
            pantallas = self.webview.screens
            principal = pantallas[0]
            ancho = max(880, min(ancho, int(principal.width * 0.92)))
            alto = max(600, min(alto, int(principal.height * 0.90)))
            dentro = any(p.x <= (x or -99999) < p.x + p.width - 120 and p.y <= (y or -99999) < p.y + p.height - 80
                         for p in pantallas)
            if not dentro:          # la pantalla donde estaba ya no existe: centrar
                x = y = None
        except Exception:  # noqa: BLE001
            x = y = None
        return ancho, alto, x, y

    def _hwnd(self) -> int:
        try:
            return int(self.w.native.Handle.ToInt64())
        except Exception:  # noqa: BLE001
            return 0

    def _al_mostrarse(self):
        _barra_oscura(self._hwnd())

    def _al_minimizarse(self):
        # Esconderla en la bandeja no cuenta como minimizar, ni el aviso tardío que llega justo al volver a
        # mostrarla (el truco de «siempre encima» rehace la ventana en algunos sistemas).
        if not self._oculta and time.time() - self._mostrada_en > 1.5:
            self._minimizada = True

    def _al_cerrar(self):
        if self.app.saliendo:
            return True
        self._recordar_medidas()
        return self.app.al_cerrar_ventana()       # False = no cerrar (se queda en la bandeja)

    def _recordar_medidas(self):
        try:
            w = self.w
            maximizada = False
            if ES_WINDOWS:
                maximizada = bool(ctypes.windll.user32.IsZoomed(self._hwnd()))
            datos = {"maximizada": maximizada}
            if not maximizada and not self._minimizada and w.width and w.height:
                datos.update(ancho=w.width, alto=w.height, x=w.x, y=w.y)
            else:
                datos = {**self.app.preferencias.get("ventana", {}), "maximizada": maximizada}
            self.app.preferencias["ventana"] = datos
            self.app.guardar_preferencias()
        except Exception:  # noqa: BLE001
            pass

    def bucle(self, al_empezar):
        def empezar():
            self._listo.set()
            al_empezar()
        self.webview.start(empezar, gui="edgechromium" if ES_WINDOWS else None, debug=False, private_mode=False,
                           storage_path=str(CARPETA_DATOS / "ventana"), icon=_icono("ico"))

    def mostrar(self):
        if not self._listo.wait(15):
            return
        self._oculta = False
        self._mostrada_en = time.time()
        try:
            self.w.show()
            if self._minimizada or (ES_WINDOWS and ctypes.windll.user32.IsIconic(self._hwnd())):
                self.w.restore()
            self._minimizada = False
            # traer al frente aunque Windows no quiera (truco: «siempre encima» un instante)
            self.w.on_top = True
            threading.Timer(0.4, lambda: setattr(self.w, "on_top", False)).start()
            _barra_oscura(self._hwnd())
        except Exception:  # noqa: BLE001
            pass

    def ocultar(self):
        self._oculta = True
        try:
            self.w.hide()
        except Exception:  # noqa: BLE001
            pass

    def minimizar(self):
        if not self._oculta:
            try:
                self.w.minimize()
                self._minimizada = True
            except Exception:  # noqa: BLE001
                pass

    def restaurar(self):
        if not self._oculta:
            try:
                self.w.restore()
                self._minimizada = False
            except Exception:  # noqa: BLE001
                pass

    def visible(self) -> bool:
        if self._oculta:
            return False
        hwnd = self._hwnd() if ES_WINDOWS else 0
        if hwnd:                          # en Windows, preguntar a la propia ventana
            u = ctypes.windll.user32
            return bool(u.IsWindowVisible(hwnd)) and not u.IsIconic(hwnd)
        return not self._minimizada

    def ir_a(self, url: str):
        try:
            self.w.load_url(url)
        except Exception:  # noqa: BLE001
            pass

    def cerrar(self):
        self._recordar_medidas()
        try:
            self.w.destroy()
        except Exception:  # noqa: BLE001
            pass


def _buscar_navegador_app() -> str | None:
    """Edge (siempre está en Windows 10/11) o Chrome, para abrir la interfaz en modo app."""
    if os.environ.get("PILOTOPC_NAVEGADOR"):
        return os.environ["PILOTOPC_NAVEGADOR"]
    candidatos = []
    if ES_WINDOWS:
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                     os.environ.get("LOCALAPPDATA")):
            if base:
                candidatos += [Path(base) / "Microsoft/Edge/Application/msedge.exe",
                               Path(base) / "Google/Chrome/Application/chrome.exe"]
    for c in candidatos:
        if c.exists():
            return str(c)
    for nombre in ("msedge", "microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
        ruta = shutil.which(nombre)
        if ruta:
            return ruta
    return None


class VentanaNavegador(_Ventana):
    """Plan B: Edge/Chrome en modo aplicación (sin barra de direcciones), con un perfil solo para PilotoPC.
    Si tampoco hay, se abre en el navegador normal."""
    nombre = "navegador"

    def __init__(self, app: "App", url: str, oculta: bool):
        self.app = app
        self.url = url
        self.exe = _buscar_navegador_app()
        self.proc: subprocess.Popen | None = None
        self._fin = threading.Event()
        self._oculta = oculta
        self.nombre = "edge" if self.exe else "navegador"

    def bucle(self, al_empezar):
        threading.Thread(target=al_empezar, daemon=True).start()
        if not self._oculta:
            self.mostrar()
        while not self._fin.wait(0.5):
            pass

    def _abierta(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def mostrar(self):
        self._oculta = False
        if self._abierta():          # ya está abierta: traerla al frente, nunca abrir otra
            for hwnd in _ventanas_del_proceso(self.proc.pid):
                _al_frente(hwnd)
            return
        if not self.exe:
            webbrowser.open(self.url)
            return
        g = self.app.preferencias.get("ventana", {})
        args = [self.exe, f"--app={self.url}", f"--user-data-dir={CARPETA_DATOS / 'ventana_edge'}",
                f"--window-size={int(g.get('ancho') or 1240)},{int(g.get('alto') or 820)}",
                "--no-first-run", "--no-default-browser-check", "--disable-features=Translate",
                f"--default-background-color={FONDO.lstrip('#')}ff"]
        if os.environ.get("PILOTOPC_NAVEGADOR_ARGS"):
            args += os.environ["PILOTOPC_NAVEGADOR_ARGS"].split()
        flags = subprocess.CREATE_NO_WINDOW if ES_WINDOWS else 0
        try:
            self.proc = subprocess.Popen(args, creationflags=flags, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)
        except OSError:
            self.exe = None
            webbrowser.open(self.url)

    def minimizar(self):
        if self._abierta():
            for hwnd in _ventanas_del_proceso(self.proc.pid):
                ctypes.windll.user32.ShowWindow(hwnd, 6)   # SW_MINIMIZE

    def restaurar(self):
        if self._abierta():
            for hwnd in _ventanas_del_proceso(self.proc.pid):
                ctypes.windll.user32.ShowWindow(hwnd, 9)   # SW_RESTORE

    def visible(self) -> bool:
        if not self._abierta():
            return False
        if not ES_WINDOWS:
            return True
        return any(not ctypes.windll.user32.IsIconic(h) for h in _ventanas_del_proceso(self.proc.pid))

    def ir_a(self, url: str):
        self.url = url
        if self._abierta():
            self.cerrar_ventana()
            self.mostrar()

    def cerrar_ventana(self):
        if self._abierta():
            try:
                self.proc.terminate()
                self.proc.wait(5)
            except Exception:  # noqa: BLE001
                pass

    def cerrar(self):
        self.cerrar_ventana()
        self._fin.set()


# ------------------------------------------------------------------------------- bandeja ----
class Bandeja:
    """El icono junto al reloj, con su menú. Si no se puede crear, la app funciona igual."""

    def __init__(self, app: "App"):
        import pystray  # noqa: PLC0415
        from PIL import Image  # noqa: PLC0415
        self.app = app
        self.pystray = pystray
        ruta = _icono("png")
        imagen = Image.open(ruta) if ruta else Image.new("RGBA", (64, 64), (34, 211, 238, 255))
        M = pystray.MenuItem
        n = app.nucleo
        menu = pystray.Menu(
            M("Abrir PilotoPC", lambda: app.mostrar(), default=True),
            M("Detener la tarea", lambda: n.detener(), visible=lambda _: n.ocupado),
            pystray.Menu.SEPARATOR,
            M("Acceso desde el móvil", lambda: app.alternar_remoto(), checked=lambda _: app.remoto_activo()),
            M("Buscar actualizaciones", lambda: app.buscar_actualizacion()),
            pystray.Menu.SEPARATOR,
            M("Salir de PilotoPC", lambda: app.salir(preguntar=True)),
        )
        self.icono = pystray.Icon("PilotoPC", imagen, TITULO, menu)
        self._hilo = threading.Thread(target=self.icono.run, name="bandeja", daemon=True)
        self._hilo.start()

    def texto(self, texto: str):
        try:
            self.icono.title = texto[:120]
            self.icono.update_menu()
        except Exception:  # noqa: BLE001
            pass

    def avisar(self, texto: str, titulo: str = TITULO):
        try:
            if self.icono.HAS_NOTIFICATION:
                self.icono.notify(texto[:250], titulo[:60])
        except Exception:  # noqa: BLE001
            pass

    def quitar(self):
        try:
            self.icono.stop()
        except Exception:  # noqa: BLE001
            pass


# ----------------------------------------------------------------------------------- app ----
class App:
    def __init__(self, minimizado: bool = False, forzar_ventana: str | None = None):
        from .actualizador import Actualizador
        from .nucleo import Nucleo
        from .servidor import Servidor
        self.minimizado = minimizado
        self.forzar_ventana = forzar_ventana or os.environ.get("PILOTOPC_VENTANA")
        self.saliendo = False
        self.preferencias = _leer_json(ARCHIVO_VENTANA)
        self._apartada_por_mi = False
        self._cerrojo_salida = threading.Lock()
        self.nucleo = Nucleo()
        self.servidor = Servidor(self.nucleo, shell=self)
        self.actualizador = Actualizador(self.nucleo, self._reiniciar_para_actualizar)
        self.servidor.extras["actualizador"] = self.actualizador
        self.servidor.extras.setdefault("al_ver_pantalla", []).append(self._al_ver_pantalla)
        self.servidor.al_cambiar_puerto = lambda _p: self.ventana and self.ventana.ir_a(self.servidor.url_local())
        self.ventana: _Ventana | None = None
        self.bandeja: Bandeja | None = None
        self.nucleo.oyentes_estado.append(self._al_cambiar_estado)
        self.nucleo.oyentes_evento.append(self._al_evento)

    # ------------------------------------------------------------------ arranque ----
    def ejecutar(self) -> int:
        try:
            self.servidor.iniciar()
        except Exception as e:  # noqa: BLE001
            _avisar_error(f"PilotoPC no pudo arrancar su servidor interno:\n{e}\n\n"
                          "Cierra otras copias de PilotoPC o reinicia el PC.")
            return 1
        url = self.servidor.url_local()
        self.ventana = self._crear_ventana(url)
        self.nucleo.log(f"🚀 PilotoPC {VERSION} listo · ventana: {self.ventana.nombre}", "titulo")
        try:
            self.bandeja = Bandeja(self)
        except Exception as e:  # noqa: BLE001
            self.bandeja = None
            self.nucleo.log(f"ℹ Sin icono junto al reloj ({e}). Cerrar la ventana cerrará PilotoPC.", "aviso")
        try:
            self.ventana.bucle(self._tras_abrir)
        finally:
            if not self.saliendo:      # la ventana se cerró por su cuenta (p. ej., Edge): apagar con orden
                self.salir(preguntar=False, desde_bucle=True)
        return 0

    def _crear_ventana(self, url: str) -> _Ventana:
        oculta = self.minimizado
        if self.forzar_ventana != "navegador":
            try:
                return VentanaWebView(self, url, oculta)
            except Exception as e:  # noqa: BLE001
                self.nucleo.log(f"ℹ La ventana integrada no está disponible ({e.__class__.__name__}: {e}); "
                                "uso Edge en modo app.", "aviso")
        return VentanaNavegador(self, url, oculta)

    def _tras_abrir(self):
        """Ya hay ventana: lo que antes hacía la ventana vieja al arrancar."""
        n = self.nucleo
        threading.Thread(target=n.comprobar_modelo, name="modelo", daemon=True).start()
        self._avisar_si_actualizado()
        self.actualizador.iniciar(primera_en=6)
        from .sistema import inicio_con_windows
        error = inicio_con_windows(bool(n.cfg["general"].get("iniciar_con_windows", True)))
        if error:
            n.log(f"⚠ No pude configurar el inicio con Windows: {error}", "aviso")
        if self.minimizado and self.bandeja and not self.preferencias.get("avisado_inicio"):
            self.preferencias["avisado_inicio"] = True
            self.guardar_preferencias()
            self.bandeja.avisar("PilotoPC se ha abierto al encender el PC. Está aquí, junto al reloj.")

    def _avisar_si_actualizado(self):
        from .actualizar import leer_marca
        info = leer_marca()
        if not info:
            return
        notas = f" ({'; '.join(info['notas'])})" if info.get("notas") else ""
        self.nucleo.log(f"✅ PilotoPC se ha actualizado de la versión {info.get('anterior')} a la "
                        f"{info.get('version')}{notas}.", "resultado")
        self.servidor.extras["novedades"] = {**info, "cuando": time.time()}
        self.nucleo.emitir({"t": "actualizado", **info})
        # tras cada actualización, revisar que todo sigue bien
        threading.Timer(8, lambda: self.nucleo.diagnosticar()).start()

    # --------------------------------------------------------------- la ventana ----
    def mostrar(self):
        if self.ventana and not self.saliendo:
            self._apartada_por_mi = False
            self.ventana.mostrar()

    def al_cerrar_ventana(self) -> bool:
        """X de la ventana. Devuelve True si de verdad hay que cerrarla."""
        if self.bandeja and self.nucleo.cfg["general"].get("cerrar_a_bandeja", True):
            self.ventana.ocultar()
            if not self.preferencias.get("avisado_bandeja"):
                self.preferencias["avisado_bandeja"] = True
                self.guardar_preferencias()
                self.bandeja.avisar("PilotoPC sigue funcionando aquí, junto al reloj, para que puedas usarlo "
                                    "desde el móvil. Para cerrarlo del todo: clic derecho › Salir.")
            return False
        threading.Thread(target=self.salir, kwargs={"preguntar": True}, daemon=True).start()
        return False                      # salir() cierra la ventana cuando ha terminado de apagar

    def apartar_ventana_durante_tarea(self):
        """Las tareas que miran la pantalla no deben ver la ventana de PilotoPC encima."""
        v = self.ventana
        if v and v.visible():
            v.minimizar()
            self._apartada_por_mi = True

    def devolver_ventana(self):
        if self._apartada_por_mi and self.ventana:
            self._apartada_por_mi = False
            self.ventana.restaurar()

    def guardar_preferencias(self):
        _guardar_json(ARCHIVO_VENTANA, self.preferencias)

    # ----------------------------------------------------------- avisos y estado ----
    def _al_ver_pantalla(self, nombre: str, empieza: bool):
        """Aviso discreto en el PC cuando alguien empieza a ver la pantalla desde fuera."""
        if empieza and self.bandeja:
            self.bandeja.avisar(f"«{nombre}» está viendo tu pantalla. Puedes cortarlo en PilotoPC › Inicio.",
                                "PilotoPC · pantalla compartida")

    def _al_cambiar_estado(self, ocupado: bool):
        if self.bandeja:
            t = self.nucleo.trabajo or {}
            self.bandeja.texto(f"PilotoPC · trabajando: {t.get('instruccion', '')[:80]}" if ocupado else TITULO)
        if not ocupado:
            threading.Timer(0.8, self.devolver_ventana).start()

    def _al_evento(self, ev: dict):
        if ev.get("t") != "fin_tarea" or not self.bandeja:
            return
        if self.ventana and self.ventana.visible() and not self._apartada_por_mi:
            return                        # lo está viendo en la ventana: no hace falta avisar
        if ev.get("detenido"):
            titulo = "⏹ Tarea detenida"
        elif ev.get("ok"):
            titulo = "✅ Tarea terminada"
        else:
            titulo = "⚠ La tarea no se completó"
        texto = (ev.get("resumen") or ev.get("instruccion") or "").strip()
        self.bandeja.avisar(texto or "Abre PilotoPC para ver el resultado.", titulo)

    def remoto_activo(self) -> bool:
        return bool(self.nucleo.cfg["remoto"].get("activo"))

    def alternar_remoto(self):
        nuevo = not self.remoto_activo()
        threading.Thread(target=self.servidor.cambiar_ajustes, args=({"remoto": {"activo": nuevo}},),
                         daemon=True).start()

    def buscar_actualizacion(self):
        aviso = self.actualizador.buscar(automatica=False)
        if aviso and self.bandeja:
            self.bandeja.avisar(aviso)

    # ------------------------------------------------------------------- salida ----
    def _reiniciar_para_actualizar(self, cambios: dict):
        from .actualizar import relanzar
        oculta = not (self.ventana and self.ventana.visible())
        relanzar(cambios, argumentos=["--minimizado"] if oculta else [])
        threading.Timer(1.2, lambda: self.salir(preguntar=False, parar_motor=False)).start()

    def salir(self, preguntar: bool = False, parar_motor: bool = True, desde_bucle: bool = False):
        n = self.nucleo
        if preguntar and n.ocupado and not _preguntar("Hay una tarea en marcha. ¿Detenerla y cerrar PilotoPC?"):
            return
        with self._cerrojo_salida:
            if self.saliendo:
                return
            self.saliendo = True
        if n.ocupado:
            n.detener()
            n.esperar_fin(8)
        self.actualizador.detener()
        for nombre in ("tunel", "programador"):
            extra = self.servidor.extras.get(nombre)
            if extra and hasattr(extra, "detener"):
                try:
                    extra.detener()
                except Exception:  # noqa: BLE001
                    pass
        try:
            n.desconectar_bot()
        except Exception:  # noqa: BLE001
            pass
        self.servidor.detener()
        if parar_motor:
            from . import motor
            try:
                motor.parar(n.log)
            except Exception:  # noqa: BLE001
                pass
        if self.bandeja:
            self.bandeja.quitar()
        if self.ventana and not desde_bucle:
            self.ventana.cerrar()


def main(minimizado: bool = False, ventana: str | None = None) -> int:
    from .control import activar_dpi
    from .sistema import InstanciaUnica
    instancia = InstanciaUnica()
    if not instancia.adquirir() and InstanciaUnica.avisar_a_la_abierta():
        return 0                          # ya estaba abierto: lo hemos traído al frente
    activar_dpi()
    if ES_WINDOWS:
        try:  # icono propio en la barra de tareas (y no el de Python)
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PilotoPC.App")
        except Exception:  # noqa: BLE001
            pass
    app = App(minimizado=minimizado, forzar_ventana=ventana)
    instancia.al_avisar = app.mostrar
    try:
        return app.ejecutar()
    finally:
        instancia.liberar()
