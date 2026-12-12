"""🩺 Comprobar todo: revisa en este PC que cada parte de PilotoPC funciona y dice cómo arreglar lo que no.

Solo lee y prueba (no cambia nada). Lo lanza «Revisar ahora» en Ajustes › Diagnóstico y se ejecuta solo tras cada actualización.
"""
from __future__ import annotations

import importlib.util
import json
import re
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import VERSION
from .config import CARPETA_BOT, CARPETA_REGISTROS, RAIZ

OK, AVISO, ERROR, INFO = "ok", "aviso", "error", "info"
ICONOS = {OK: "✅", AVISO: "⚠️", ERROR: "❌", INFO: "ℹ️"}
LIBRERIAS = {"requests": "requests", "PIL": "pillow", "mss": "mss", "pyautogui": "pyautogui", "pynput": "pynput",
             "playwright": "playwright", "qrcode": "qrcode", "pyperclip": "pyperclip", "psutil": "psutil",
             "aiohttp": "aiohttp", "cryptography": "cryptography", "av": "av", "numpy": "numpy",
             "pystray": "pystray"}
if sys.platform.startswith("win"):
    LIBRERIAS.update({"webview": "pywebview", "dxcam": "dxcam", "pyaudiowpatch": "PyAudioWPatch"})
ES_WINDOWS = sys.platform.startswith("win")


def _sin_ventana() -> int:
    return subprocess.CREATE_NO_WINDOW if ES_WINDOWS else 0


def _powershell(script: str, timeout: float = 20) -> str | None:
    if not ES_WINDOWS:
        return None
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                           capture_output=True, text=True, timeout=timeout, creationflags=_sin_ventana())
        return r.stdout
    except (OSError, subprocess.SubprocessError):
        return None


# ----------------------------------------------------------------------- comprobaciones ----

def c_version(cfg):
    from .actualizar import hay_actualizacion
    try:
        nueva = hay_actualizacion(cfg.get("actualizaciones", {}))
    except Exception as e:
        return AVISO, f"PilotoPC {VERSION}. No pude mirar si hay versión nueva en GitHub: {e}"
    if nueva:
        return AVISO, f"PilotoPC {VERSION}: hay una versión nueva ({nueva}), se instalará sola en unos minutos."
    return OK, f"PilotoPC {VERSION} (la última versión)."


def c_python(cfg):
    v = sys.version.split()[0]
    entorno = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    if sys.version_info < (3, 10):
        return ERROR, f"Python {v} es demasiado antiguo. Vuelve a ejecutar INSTALAR.bat."
    if not entorno:
        return AVISO, f"Python {v}, pero no se usa la carpeta .venv. Abre PilotoPC con el icono del Escritorio."
    return OK, f"Python {v} (entorno propio .venv)."


def c_librerias(cfg):
    faltan = [pip for mod, pip in LIBRERIAS.items() if importlib.util.find_spec(mod) is None]
    if faltan:
        return ERROR, "Faltan librerías: " + ", ".join(faltan) + ". Vuelve a ejecutar INSTALAR.bat."
    return OK, f"Librerías de Python completas ({len(LIBRERIAS)})."


def c_disco(cfg):
    from .espacio import MOVER, discos_importantes, libre, tam
    datos = [(d, libre(r)) for d, r in discos_importantes()]
    datos = [(d, b) for d, b in datos if b is not None]
    if not datos:
        return None
    d, b = min(datos, key=lambda x: x[1])
    if b < 1024 ** 3:
        return ERROR, (f"El disco {d} está casi lleno (quedan {tam(b)}): la IA, las actualizaciones y las librerías "
                       f"pueden fallar. Libera espacio o haz doble clic en {MOVER} (en la carpeta de PilotoPC) "
                       "para llevar PilotoPC y la IA a otro disco.")
    if b < 5 * 1024 ** 3:
        return AVISO, (f"Queda poco espacio en el disco {d} ({tam(b)}). Si se llena, libera espacio o usa "
                       f"{MOVER} (en la carpeta de PilotoPC) para llevar PilotoPC y la IA a otro disco.")
    return OK, "Espacio en disco suficiente (" + ", ".join(f"{d} {tam(b)} libres" for d, b in datos) + ")."


def c_ia(cfg, nucleo=None):
    """Pide a la IA una respuesta de verdad y mide si va bien: tiempo, si razona por dentro
    antes de responder y qué parte cabe en la gráfica. Si algo se puede arreglar solo, lo arregla."""
    from .llm import ClienteLLM, ErrorLLM
    cl = ClienteLLM(cfg["llm"], lambda *a, **k: None)
    ok, msg = cl.comprobar()
    if not ok:
        return ERROR, f"IA: {msg}"
    prueba = ClienteLLM(dict(cfg["llm"], tiempo_max=150), lambda *a, **k: None)
    try:
        d = prueba.probar()
    except ErrorLLM as e:
        return ERROR, f"IA: no responde bien a una prueba ({e})"
    modelo = d["modelo"]
    medidas = [f"respondió en {d['segundos']:.1f} s"]
    if d.get("carga", 0) >= 1:
        medidas.append(f"cargarla tardó {d['carga']:.0f} s")
    if d.get("tokens_s"):
        medidas.append(f"{d['tokens_s']:.0f} tokens/s")
    pct = d.get("pct_gpu")
    if pct is not None:
        medidas.append(f"{pct}% en la gráfica")
    problemas, arreglos = [], []
    if d.get("razona") and not cfg["llm"].get("pensar"):
        problemas.append("razona por dentro antes de cada respuesta (por eso cada paso tarda tanto)")
        arreglos.append(("razona", {"modelo": modelo}))
    if pct is not None and pct < 95:
        problemas.append(f"solo cabe un {pct}% en la gráfica y el resto va por el procesador")
        arreglos.append(("cpu", {"pct": pct, "contexto": int(cfg["llm"].get("contexto", 16384))}))

    def arreglar():
        for tipo, datos in arreglos:
            nucleo.problema_ia(tipo, datos)

    if problemas:
        texto = f"IA lenta ({modelo}): " + "; ".join(problemas) + f". [{', '.join(medidas)}]"
        if nucleo is not None:
            return AVISO, texto + " Lo arreglo solo:", arreglar
        return AVISO, texto
    lento = d["segundos"] - d.get("carga", 0) > 15
    return (AVISO if lento else OK), f"IA {'lenta' if lento else 'lista'}: {modelo} · {', '.join(medidas)}."


def c_pantalla(cfg):
    from .util import abrir_mss
    with abrir_mss() as s:
        mon = s.monitors[1] if len(s.monitors) > 1 else s.monitors[0]
        s.grab({"left": mon["left"], "top": mon["top"], "width": 32, "height": 32})
        n = len(s.monitors) - 1
    return OK, f"Captura de pantalla OK ({mon['width']}x{mon['height']}, {n} monitor(es))."


def c_navegador(cfg):
    from playwright.sync_api import sync_playwright
    cn = cfg.get("navegador", {})
    canal = cn.get("canal", "chromium")
    kw = {"headless": True}
    if canal in ("chrome", "msedge"):
        kw["channel"] = canal
    if cn.get("ruta_ejecutable"):
        kw["executable_path"] = cn["ruta_ejecutable"]
    t = time.time()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(**kw)
            pg = b.new_page()
            pg.set_content("<title>ok</title><p>PilotoPC</p>")
            titulo = pg.title()
            version = b.version
            b.close()
    except Exception as e:
        texto = str(e).splitlines()[0][:200]
        if "Executable doesn't exist" in str(e) or "playwright install" in str(e):
            return ERROR, (f"Navegador ({canal}) no instalado. Vuelve a ejecutar INSTALAR.bat "
                           "o cambia el navegador a «chrome» o «msedge» en Ajustes › Navegador.")
        return ERROR, f"El navegador ({canal}) no arranca: {texto}"
    if titulo != "ok":
        return AVISO, f"El navegador ({canal}) arranca pero no responde bien."
    return OK, f"Navegador {canal} {version} arranca bien ({time.time() - t:.1f} s)."


def c_minecraft(cfg):
    from .util import RUTAS_NODE, buscar_programa
    node = buscar_programa("node", RUTAS_NODE)
    if not node:
        return AVISO, "Node.js no está instalado: el bot de Minecraft no funcionará. Vuelve a ejecutar INSTALAR.bat."
    try:
        v = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=10,
                           creationflags=_sin_ventana()).stdout.strip()
    except (OSError, subprocess.SubprocessError) as e:
        return AVISO, f"Node.js no responde: {e}"
    mayor = int((re.findall(r"\d+", v) or ["0"])[0])
    if mayor < 22:
        return AVISO, f"Node.js {v} es antiguo (hace falta 22 o más) para el bot de Minecraft. Ejecuta INSTALAR.bat."
    if not (CARPETA_BOT / "node_modules" / "mineflayer").exists():
        return INFO, f"Node.js {v} OK. Las piezas del bot se descargarán solas la primera vez que uses Minecraft."
    return OK, f"Bot de Minecraft listo (Node.js {v})."


def c_movil(cfg, nucleo=None):
    from .servidor.descubrir import PUERTO_DESCUBRIR, ip_local
    cr = cfg.get("remoto", {})
    srv = getattr(nucleo, "servidor", None)
    if not cr.get("activo"):
        return AVISO, "Acceso desde el móvil DESACTIVADO: actívalo en PilotoPC › Dispositivos."
    puerto = (srv.puerto if srv and srv.puerto else None) or int(cr.get("puerto", 8765))
    import requests
    s = requests.Session()
    s.trust_env = False
    try:
        hola = s.get(f"http://127.0.0.1:{puerto}/api/hola", timeout=5).json()
    except Exception as e:  # noqa: BLE001
        return ERROR, (f"El acceso desde el móvil está activado pero PilotoPC no responde en el puerto {puerto} "
                       f"(¿está abierto? ¿otro programa usa ese puerto?): {e.__class__.__name__}")
    udp = False
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
            so.settimeout(2)
            so.sendto(b"PILOTOPC?", ("127.0.0.1", PUERTO_DESCUBRIR))
            udp = b"PilotoPC" in so.recvfrom(1024)[0]
    except OSError:
        pass
    ip = ip_local()
    vinculados = len(srv.dispositivos.lista()) if srv else None
    partes = [f"WiFi http://{ip}:{puerto}/"]
    if vinculados is not None:
        partes.append(f"{vinculados} dispositivo(s) vinculado(s)" if vinculados else "ningún dispositivo vinculado aún")
    app = hola.get("app_android", {}).get("versionName")
    if app:
        partes.append(f"app Android {app}")
    texto = "Acceso desde el móvil activo · " + " · ".join(partes) + "."
    if not udp:
        return AVISO, texto + " La búsqueda automática en la WiFi no responde (se puede vincular con el QR igual)."
    if ip.startswith("127."):
        return AVISO, texto + " No encuentro la IP de la WiFi: ¿está el PC conectado a la red?"
    return OK, texto


def c_motor(cfg):
    """El motor de IA integrado (Ollama escondido dentro de PilotoPC)."""
    from . import motor
    from .util import RUTAS_OLLAMA, buscar_programa
    cl = cfg["llm"]
    if not motor.integrado(cl):
        if cl.get("backend", "ollama") != "ollama":
            return None                       # otro servidor de IA: lo revisa «IA»
        return INFO, "Motor de IA: usas tu propio Ollama (el motor integrado está desactivado en Ajustes)."
    exe = buscar_programa("ollama", RUTAS_OLLAMA)
    if not exe:
        return ERROR, "Motor de IA: no encuentro Ollama en este PC. Vuelve a ejecutar INSTALAR.bat (lo instala solo)."
    ok = motor.responde(cl, 3)
    if not ok:
        ok = bool(motor.asegurar(cl))
    if not ok:
        return ERROR, ("Motor de IA: no arranca. Mira registros\\motor_ia.log o reinicia el PC; si sigue igual, "
                       "vuelve a ejecutar INSTALAR.bat.")
    otra = motor.procesos_app_ollama()
    detalle = "escondido dentro de PilotoPC" if motor.nuestro() else "lo abrió otro programa, PilotoPC lo usa igual"
    if otra:
        return AVISO, f"Motor de IA funcionando ({detalle}), pero la app de Ollama sigue abierta: ciérrala junto al reloj."
    return OK, f"Motor de IA funcionando ({detalle})."


def c_ventana(cfg):
    """La ventana integrada (WebView2) y el icono junto al reloj."""
    if not ES_WINDOWS:
        return None
    faltan = [n for m, n in (("webview", "pywebview"), ("pystray", "pystray")) if importlib.util.find_spec(m) is None]
    if faltan:
        return AVISO, ("Ventana: faltan " + ", ".join(faltan) + "; PilotoPC se abre en Edge mientras tanto. "
                       "Se instalan solas al abrir PilotoPC con internet (o con INSTALAR.bat).")
    version = None
    import winreg
    for raiz, ruta in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
                       (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}")):
        try:
            with winreg.OpenKey(raiz, ruta) as k:
                version = winreg.QueryValueEx(k, "pv")[0]
                if version and version != "0.0.0.0":
                    break
        except OSError:
            continue
    if not version or version == "0.0.0.0":
        return AVISO, ("Ventana: falta «Microsoft Edge WebView2» (viene con Windows 11). PilotoPC se abre en Edge "
                       "mientras tanto; para la ventana propia instálalo desde microsoft.com/edge/webview2.")
    return OK, f"Ventana integrada lista (WebView2 {version})."


def c_red_privada(cfg):
    salida = _powershell("Get-NetConnectionProfile | ForEach-Object { $_.Name + '|' + $_.NetworkCategory }")
    if salida is None:
        return None
    redes = [l.split("|", 1) for l in salida.splitlines() if "|" in l]
    if not redes:
        return AVISO, "No pude leer el tipo de red de Windows."
    publicas = [n for n, c in redes if c.strip().lower() == "public"]
    if publicas:
        return ERROR, ("Tu red «" + ", ".join(publicas) + "» está como PÚBLICA: el móvil no podrá conectar. Cámbiala a "
                       "Privada: Configuración → Red e Internet → Wi-Fi (o Ethernet) → tu red → Tipo de perfil de red: Privada.")
    return OK, "Red de Windows en modo Privada (" + ", ".join(n for n, _ in redes) + ")."


def c_firewall(cfg):
    if not ES_WINDOWS:
        return None
    exes = {Path(p) for p in (sys.executable, getattr(sys, "_base_executable", "")) if p}
    exes |= {p.with_name(n) for p in list(exes) for n in ("python.exe", "pythonw.exe")}
    lista = ",".join("'" + str(p).replace("'", "''") + "'" for p in sorted(exes) if p.exists())
    if not lista:
        return None
    script = (f"$r = foreach ($p in @({lista})) {{ Get-NetFirewallApplicationFilter -Program $p -ErrorAction SilentlyContinue "
              "| Get-NetFirewallRule -ErrorAction SilentlyContinue | Where-Object { $_.Direction -eq 'Inbound' -and "
              "$_.Enabled -eq 'True' } }; $r | ForEach-Object { [string]$_.Action + '|' + [string]$_.Profile }")
    salida = _powershell(script, timeout=40)
    if salida is None:
        return AVISO, "No pude revisar el Firewall de Windows."
    reglas = [l.split("|", 1) for l in salida.splitlines() if "|" in l]
    if any(a.strip() == "Block" for a, _ in reglas):
        return ERROR, ("El Firewall de Windows BLOQUEA Python: el móvil no podrá conectar. Abre «Firewall de Windows "
                       "Defender → Permitir una aplicación», busca Python y marca «Privada».")
    privadas = [p for a, p in reglas if a.strip() == "Allow" and any(x in p for x in ("Private", "Any"))]
    if privadas:
        return OK, "Firewall de Windows: Python tiene permiso en redes privadas."
    return AVISO, ("No veo permiso del Firewall para Python. Si el móvil no conecta: «Firewall de Windows Defender → "
                   "Permitir una aplicación» → Python → marca «Privada».")


def c_inicio(cfg):
    if not ES_WINDOWS:
        return None
    from .sistema import CLAVE_RUN, NOMBRE_RUN, comando_inicio
    import winreg
    quiere = bool(cfg["general"].get("iniciar_con_windows", True))
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_RUN) as k:
            valor = winreg.QueryValueEx(k, NOMBRE_RUN)[0]
    except OSError:
        valor = None
    if quiere and valor == comando_inicio():
        return OK, "Se abre solo al encender el PC."
    if quiere:
        return AVISO, "Debería abrirse al encender el PC pero no está registrado; cierra y abre PilotoPC."
    return INFO, "No se abre al encender el PC (lo puedes activar en Ajustes › General)."


COMPROBACIONES = (
    ("Versión", c_version), ("Python", c_python), ("Librerías", c_librerias), ("Disco", c_disco),
    ("Ventana", c_ventana),
    ("Motor", c_motor), ("IA", c_ia),
    ("Pantalla", c_pantalla), ("Navegador", c_navegador), ("Minecraft", c_minecraft), ("Móvil", c_movil),
    ("Red", c_red_privada), ("Firewall", c_firewall), ("Inicio", c_inicio),
)


def comprobar_todo(cfg: dict, nucleo=None, log=print) -> list[tuple[str, str, str]]:
    """Ejecuta todas las comprobaciones, las va escribiendo en `log` y guarda un informe en registros/."""
    log("🩺 Comprobando todo PilotoPC en este PC…", "titulo")
    resultados = []
    for nombre, f in COMPROBACIONES:
        try:
            r = f(cfg, nucleo) if f in (c_movil, c_ia) else f(cfg)
        except Exception as e:
            r = (ERROR, f"{nombre}: fallo inesperado al comprobar ({e.__class__.__name__}: {e})")
        if r is None:
            continue
        estado, texto, despues = (r + (None,))[:3]
        resultados.append((nombre, estado, texto))
        log(f"   {ICONOS[estado]} {texto}", {OK: "resultado", AVISO: "aviso", ERROR: "error"}.get(estado, "info"))
        if despues:
            try:
                despues()
            except Exception as e:  # noqa: BLE001
                log(f"   ⚠ No pude arreglarlo solo: {e}", "aviso")
    n_err = sum(1 for _, e, _ in resultados if e == ERROR)
    n_av = sum(1 for _, e, _ in resultados if e == AVISO)
    if n_err == 0 and n_av == 0:
        log("🩺 Todo correcto: PilotoPC está listo para usarse.", "resultado")
    else:
        log(f"🩺 Resultado: {n_err} problema(s) y {n_av} aviso(s). Arriba tienes qué hacer con cada uno.",
            "error" if n_err else "aviso")
    try:
        CARPETA_REGISTROS.mkdir(parents=True, exist_ok=True)
        informe = {"fecha": datetime.now().isoformat(timespec="seconds"), "version": VERSION, "sistema": sys.platform,
                   "resultados": [{"parte": n, "estado": e, "texto": t} for n, e, t in resultados]}
        (CARPETA_REGISTROS / "diagnostico.json").write_text(json.dumps(informe, ensure_ascii=False, indent=1),
                                                            encoding="utf-8")
    except OSError:
        pass
    return resultados


if __name__ == "__main__":  # python -m piloto.diagnostico
    from . import config
    comprobar_todo(config.cargar(), log=lambda t, nivel="info": print(t))
    print(f"(informe en {RAIZ / 'registros' / 'diagnostico.json'})")
