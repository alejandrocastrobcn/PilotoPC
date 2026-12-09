"""Cliente para el modelo de IA local.

Soporta:
  * Ollama (API nativa /api/chat) -> recomendado.
  * Cualquier servidor compatible con OpenAI (/v1/chat/completions):
    LM Studio, llama.cpp server, vLLM, Jan, KoboldCpp...

Todo corre en tu PC: no se envía nada a Internet.
"""
from __future__ import annotations

import http.client
import json
import socket
import threading
import time
from urllib.parse import urlsplit

import requests

from .util import extraer_json, imagen_a_b64


class ErrorLLM(Exception):
    pass


class Detenido(Exception):
    """Se lanza cuando el usuario pide parar (Detener, F12, móvil…)."""


class _Respuesta:
    def __init__(self, estado: int, texto: str):
        self.status_code = estado
        self.text = texto

    def json(self):
        return json.loads(self.text)


class ClienteLLM:
    def __init__(self, cfg_llm: dict, log=None, parar: threading.Event | None = None):
        self.cfg = cfg_llm
        self.log = log or (lambda *a, **k: None)
        self.parar = parar            # si se activa, se corta la petición en curso al momento
        self.sesion = requests.Session()
        self.sesion.trust_env = False  # el modelo es local: no pasar por proxies del sistema
        self._sin_think = False
        self._sin_formato = False
        self._carga_avisada = False

    # ------------------------------------------------- petición que se puede cortar ----
    def _post(self, url: str, payload: dict, cabeceras: dict | None = None) -> _Respuesta:
        """POST en un hilo aparte: mientras tanto se vigila «Detener» (corta la conexión, y Ollama deja de
        generar) y se avisa en el registro de cuánto lleva pensando la IA."""
        u = urlsplit(url)
        espera = float(self.cfg.get("tiempo_max", 300))
        clase = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
        conexion = clase(u.hostname, u.port, timeout=espera)
        ruta = (u.path or "/") + (f"?{u.query}" if u.query else "")
        cuerpo = json.dumps(payload).encode("utf-8")
        h = {"Content-Type": "application/json", **(cabeceras or {})}
        res: dict = {}

        def trabajar():
            try:
                conexion.request("POST", ruta, body=cuerpo, headers=h)
                r = conexion.getresponse()
                res["r"] = _Respuesta(r.status, r.read().decode("utf-8", "replace"))
            except Exception as e:  # noqa: BLE001 — se analiza abajo
                res["e"] = e
            finally:
                conexion.close()

        hilo = threading.Thread(target=trabajar, daemon=True)
        t0 = time.time()
        hilo.start()
        aviso = 15
        while hilo.is_alive():
            hilo.join(0.2)
            if self.parar is not None and self.parar.is_set():
                try:
                    if conexion.sock:
                        conexion.sock.shutdown(socket.SHUT_RDWR)  # corta ya: el servidor deja de generar
                except OSError:
                    pass
                raise Detenido()
            if hilo.is_alive() and time.time() - t0 >= aviso:
                self.log(f"   ⏳ La IA sigue pensando ({int(time.time() - t0)} s)… puedes pulsar Detener.", "info")
                aviso += 15
        if "e" in res:
            e = res["e"]
            if isinstance(e, (socket.timeout, TimeoutError)):
                raise requests.Timeout(str(e)) from e
            if isinstance(e, (ConnectionError, OSError, http.client.HTTPException)):
                raise requests.ConnectionError(str(e)) from e
            raise e
        return res["r"]

    def _avisar_carga(self, modelo: str):
        """La primera petición carga el modelo en la gráfica: avisarlo para que no parezca colgado."""
        if self._carga_avisada or not self.es_ollama:
            return
        self._carga_avisada = True
        try:
            cargados = [m.get("name", "") for m in self.sesion.get(self.base + "/api/ps", timeout=3).json().get("models", [])]
        except Exception:
            return
        if not _modelo_en_lista(modelo, cargados):
            self.log(f"🧠 Cargando la IA ({modelo}) en la gráfica… la primera vez tarda un poco.", "info")

    # ------------------------------------------------------------ util ----
    @property
    def base(self) -> str:
        return self.cfg.get("url", "http://localhost:11434").rstrip("/")

    @property
    def es_ollama(self) -> bool:
        return self.cfg.get("backend", "ollama") == "ollama"

    def modelo_para(self, vision: bool) -> str:
        if not vision and self.cfg.get("modelo_texto"):
            return self.cfg["modelo_texto"]
        return self.cfg.get("modelo", "")

    def _url_openai(self, ruta: str) -> str:
        b = self.base
        if not b.endswith("/v1"):
            b += "/v1"
        return b + ruta

    def _cabeceras(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self.cfg.get("api_key"):
            h["Authorization"] = f"Bearer {self.cfg['api_key']}"
        return h

    # ---------------------------------------------------------- estado ----
    def listar_modelos(self) -> list[str]:
        try:
            if self.es_ollama:
                r = self.sesion.get(self.base + "/api/tags", timeout=5)
                r.raise_for_status()
                return sorted(m["name"] for m in r.json().get("models", []))
            r = self.sesion.get(self._url_openai("/models"), headers=self._cabeceras(), timeout=5)
            r.raise_for_status()
            return sorted(m["id"] for m in r.json().get("data", []))
        except requests.RequestException as e:
            raise ErrorLLM(f"No se pudo conectar con {self.base}: {e.__class__.__name__}") from e

    def comprobar(self) -> tuple[bool, str]:
        """Devuelve (ok, mensaje legible)."""
        try:
            modelos = self.listar_modelos()
        except ErrorLLM as e:
            if self.es_ollama:
                return False, "Ollama no responde. ¿Está instalado y abierto? (https://ollama.com/download)"
            return False, str(e)
        faltan = []
        for m in {self.cfg.get("modelo"), self.cfg.get("modelo_texto")} - {None, ""}:
            if not _modelo_en_lista(m, modelos):
                faltan.append(m)
        if faltan:
            return False, "Falta descargar: " + ", ".join(faltan)
        return True, f"Listo · {self.cfg.get('modelo')}"

    def descargar_modelo(self, nombre: str, progreso=None) -> bool:
        """Descarga un modelo en Ollama mostrando el progreso."""
        if not self.es_ollama:
            raise ErrorLLM("La descarga automática solo funciona con Ollama.")
        progreso = progreso or self.log
        ultimo = -10
        try:
            with self.sesion.post(self.base + "/api/pull", json={"model": nombre, "stream": True},
                                  stream=True, timeout=(5, 3600)) as r:
                r.raise_for_status()
                for linea in r.iter_lines():
                    if not linea:
                        continue
                    d = json.loads(linea)
                    if d.get("error"):
                        raise ErrorLLM(d["error"])
                    total, hecho = d.get("total"), d.get("completed")
                    if total and hecho:
                        pct = int(hecho * 100 / total)
                        if pct >= ultimo + 10:
                            ultimo = pct
                            progreso(f"⬇ {nombre}: {pct}% de {total / 1e9:.1f} GB")
                    elif d.get("status") and d["status"] != "pulling manifest":
                        progreso(f"⬇ {nombre}: {d['status']}")
            return True
        except requests.RequestException as e:
            raise ErrorLLM(f"Error descargando {nombre}: {e}") from e

    # ------------------------------------------------------------ chat ----
    def pedir_json(self, sistema: str, usuario: str, imagenes=None, esquema: dict | None = None,
                   vision: bool = False) -> dict:
        """Pide al modelo una decisión en JSON. Reintenta si el JSON no es válido."""
        modelo = self.modelo_para(vision or bool(imagenes))
        if not modelo:
            raise ErrorLLM("No hay ningún modelo configurado (Ajustes > Modelo).")
        imgs_b64 = [imagen_a_b64(i) if not isinstance(i, str) else i for i in (imagenes or [])]
        texto_usuario = usuario
        ultimo_error = None
        for intento in range(3):
            respuesta = self._chat(modelo, sistema, texto_usuario, imgs_b64, esquema)
            try:
                return extraer_json(respuesta)
            except ValueError as e:
                ultimo_error = e
                self.log(f"⚠ Respuesta no válida del modelo (intento {intento + 1}/3), reintentando…", "aviso")
                texto_usuario = usuario + "\n\nIMPORTANTE: responde ÚNICAMENTE con un objeto JSON válido, sin texto extra."
        raise ErrorLLM(f"El modelo no devolvió JSON válido: {ultimo_error}")

    def _chat(self, modelo, sistema, usuario, imgs_b64, esquema) -> str:
        for _ in range(4):  # reintentos por incompatibilidades del servidor
            try:
                if self.es_ollama:
                    return self._chat_ollama(modelo, sistema, usuario, imgs_b64, esquema)
                return self._chat_openai(modelo, sistema, usuario, imgs_b64, esquema)
            except _Reintentar:
                continue
        raise ErrorLLM("El servidor del modelo rechazó la petición repetidamente.")

    def _chat_ollama(self, modelo, sistema, usuario, imgs_b64, esquema) -> str:
        msg_usuario = {"role": "user", "content": usuario}
        if imgs_b64:
            msg_usuario["images"] = imgs_b64
        payload = {
            "model": modelo,
            "messages": [{"role": "system", "content": sistema}, msg_usuario],
            "stream": False,
            "keep_alive": "20m",
            "options": {
                "temperature": float(self.cfg.get("temperatura", 0.2)),
                "num_ctx": int(self.cfg.get("contexto", 16384)),
            },
        }
        if not self._sin_formato:
            payload["format"] = esquema or "json"
        if not self._sin_think:
            payload["think"] = bool(self.cfg.get("pensar", False))
        self._avisar_carga(modelo)
        try:
            r = self._post(self.base + "/api/chat", payload)
        except requests.ConnectionError as e:
            raise ErrorLLM("No se puede conectar con Ollama. Ábrelo (icono de la llama) y vuelve a intentarlo.") from e
        except requests.Timeout as e:
            raise ErrorLLM("El modelo tardó demasiado en responder (sube 'tiempo máximo' en Ajustes "
                           "o usa un modelo más pequeño).") from e
        if r.status_code == 404 and "not found" in r.text.lower():
            raise ErrorLLM(f"El modelo '{modelo}' no está descargado. Pulsa 'Descargar modelo' "
                           f"o ejecuta: ollama pull {modelo}")
        if r.status_code == 400:
            txt = r.text.lower()
            if "think" in txt and not self._sin_think:
                self._sin_think = True
                raise _Reintentar()
            if "format" in txt and not self._sin_formato:
                self._sin_formato = True
                raise _Reintentar()
        if r.status_code >= 400:
            raise ErrorLLM(f"Ollama devolvió error {r.status_code}: {r.text[:300]}")
        datos = r.json()
        return datos.get("message", {}).get("content", "")

    def _chat_openai(self, modelo, sistema, usuario, imgs_b64, esquema) -> str:
        if imgs_b64:
            contenido = [{"type": "text", "text": usuario}] + [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b}"}} for b in imgs_b64
            ]
        else:
            contenido = usuario
        payload = {
            "model": modelo,
            "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": contenido}],
            "temperature": float(self.cfg.get("temperatura", 0.2)),
            "stream": False,
        }
        if esquema and not self._sin_formato:
            payload["response_format"] = {"type": "json_schema",
                                          "json_schema": {"name": "accion", "schema": esquema}}
        try:
            r = self._post(self._url_openai("/chat/completions"), payload, self._cabeceras())
        except requests.ConnectionError as e:
            raise ErrorLLM(f"No se puede conectar con {self.base}. ¿Está el servidor del modelo encendido?") from e
        except requests.Timeout as e:
            raise ErrorLLM("El modelo tardó demasiado en responder.") from e
        if r.status_code in (400, 422) and "response_format" in payload and not self._sin_formato:
            self._sin_formato = True
            raise _Reintentar()
        if r.status_code >= 400:
            raise ErrorLLM(f"El servidor devolvió error {r.status_code}: {r.text[:300]}")
        return r.json()["choices"][0]["message"].get("content") or ""


class _Reintentar(Exception):
    pass


def _modelo_en_lista(modelo: str, lista: list[str]) -> bool:
    if modelo in lista:
        return True
    if ":" not in modelo and f"{modelo}:latest" in lista:
        return True
    return False


def modo_coordenadas(cfg_llm: dict) -> str:
    """Qwen3-VL (y sucesores) usan coordenadas relativas 0-1000;
    Qwen2.5-VL usa píxeles absolutos de la imagen."""
    m = cfg_llm.get("coordenadas", "auto")
    if m in ("pixel", "norm1000"):
        return m
    nombre = (cfg_llm.get("modelo") or "").lower()
    if "qwen2.5" in nombre or "qwen2_5" in nombre:
        return "pixel"
    if "qwen3" in nombre or "qwen4" in nombre or "glm" in nombre or "ui-" in nombre:
        return "norm1000"
    return "norm1000"


def asegurar_ollama(cfg_llm: dict, log=None) -> bool:
    """Si Ollama está instalado pero cerrado, lo arranca en segundo plano.
    Devuelve True si al final responde."""
    import os
    import subprocess
    import sys
    from urllib.parse import urlparse

    from .util import RUTAS_OLLAMA, buscar_programa

    log = log or (lambda *a, **k: None)
    if cfg_llm.get("backend", "ollama") != "ollama":
        return True
    base = cfg_llm.get("url", "http://localhost:11434").rstrip("/")
    sesion = requests.Session()
    sesion.trust_env = False

    def responde():
        try:
            return sesion.get(base + "/api/version", timeout=2).ok
        except requests.RequestException:
            return False

    if responde():
        return True
    if (urlparse(base).hostname or "") not in ("localhost", "127.0.0.1", "::1"):
        return False
    exe = buscar_programa("ollama", RUTAS_OLLAMA)
    if not exe:
        return False
    log("🦙 Ollama estaba cerrado: arrancándolo…")
    try:
        app = os.path.join(os.path.dirname(exe), "ollama app.exe")
        if sys.platform.startswith("win"):
            flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
            if os.path.isfile(app):
                subprocess.Popen([app], creationflags=flags, close_fds=True)
            else:
                subprocess.Popen([exe, "serve"], creationflags=flags, close_fds=True)
        else:
            subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    except OSError as e:
        log(f"⚠ No se pudo arrancar Ollama: {e}", "aviso")
        return False
    for _ in range(40):
        time.sleep(0.5)
        if responde():
            log("🦙 Ollama listo.")
            return True
    return False
