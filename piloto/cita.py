"""La «cita»: el punto de encuentro de PilotoPC en ntfy.sh.

La dirección del túnel (https://<palabras>.trycloudflare.com) cambia cada vez que se abre PilotoPC. Para
que el móvil y el lanzador del otro ordenador la encuentren desde cualquier red, el PC la publica en un tema
secreto de ntfy.sh, CIFRADA con AES-256-GCM. El tema y la clave solo los conocen el PC y los dispositivos
vinculados (van dentro del QR). ntfy solo ve un texto ilegible; aunque alguien adivinara el tema, no podría
leerlo ni falsificarlo (GCM autentica el mensaje y el tema va como dato asociado).

Formato de cada mensaje: «p2.» + base64url(nonce de 12 bytes + texto cifrado + etiqueta).
Dentro: {"v": 2, "pc": id, "url": túnel | null, "lan": [...], "ts": segundos, ...}.
ntfy guarda los mensajes 12 h: el PC vuelve a publicar cada 6 h y cuando algo cambia.
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

SERVIDOR = "https://ntfy.sh"
PREFIJO = "p2."
TEMA_VALIDO = re.compile(r"^[A-Za-z0-9_-]{20,64}$")
REPUBLICAR_CADA = 6 * 3600


def b64(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).decode("ascii").rstrip("=")


def de_b64(texto: str) -> bytes:
    texto = str(texto or "").strip()
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def cifrar(clave: bytes, tema: str, datos: dict) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    claro = json.dumps(datos, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return PREFIJO + b64(nonce + AESGCM(clave).encrypt(nonce, claro, tema.encode("utf-8")))


def descifrar(clave: bytes, tema: str, texto: str) -> dict | None:
    """None si no es nuestro, está manipulado o la clave no es la buena."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if not isinstance(texto, str) or not texto.startswith(PREFIJO):
        return None
    try:
        crudo = de_b64(texto[len(PREFIJO):])
        datos = json.loads(AESGCM(clave).decrypt(crudo[:12], crudo[12:], tema.encode("utf-8")))
    except Exception:  # noqa: BLE001  (InvalidTag, base64 o JSON roto)
        return None
    return datos if isinstance(datos, dict) else None


def servidor_valido(url: str) -> bool:
    """Solo https (o http a este mismo PC, para pruebas)."""
    url = str(url or "")
    return bool(re.match(r"^https://[A-Za-z0-9.-]+(:\d+)?/?$", url)
                or re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?/?$", url))


def publicar(servidor: str, tema: str, texto: str, espera: float = 15, guardar: bool = True) -> None:
    """Publica en ntfy. Lanza una excepción si no se pudo."""
    import requests
    cab = {"Content-Type": "text/plain; charset=utf-8"}
    if not guardar:
        cab["Cache"] = "no"
    r = requests.post(f"{servidor.rstrip('/')}/{tema}", data=texto.encode("utf-8"), headers=cab, timeout=espera)
    if r.status_code == 429:
        raise RuntimeError("ntfy pide esperar (demasiados mensajes)")
    r.raise_for_status()


def leer(servidor: str, tema: str, desde: str = "all", espera: float = 15) -> list[dict]:
    """Mensajes guardados en un tema (los más viejos primero)."""
    import requests
    r = requests.get(f"{servidor.rstrip('/')}/{tema}/json", params={"poll": "1", "since": desde}, timeout=espera)
    r.raise_for_status()
    mensajes = []
    for linea in r.text.splitlines():
        try:
            m = json.loads(linea)
        except ValueError:
            continue
        if isinstance(m, dict) and m.get("event", "message") == "message":
            mensajes.append(m)
    return mensajes


class Cita:
    """Tema y clave de este PC (se crean una vez y se guardan en datos/cita.json)."""

    def __init__(self, archivo: Path, servidor=lambda: SERVIDOR, log=None):
        self.archivo = Path(archivo)
        self._servidor = servidor
        self.log = log or (lambda *a, **k: None)
        self._lock = threading.Lock()
        self.ultimo: dict | None = None          # lo último que se publicó (sin cifrar), para no repetir
        self.publicado = 0.0
        self.error: str | None = None
        self._cargar()

    @property
    def servidor(self) -> str:
        s = str(self._servidor() or SERVIDOR).rstrip("/")
        return s if servidor_valido(s) else SERVIDOR

    def _cargar(self):
        try:
            d = json.loads(self.archivo.read_text(encoding="utf-8"))
            if TEMA_VALIDO.match(d.get("tema", "")) and len(de_b64(d.get("clave", ""))) == 32:
                self.tema, self.clave = d["tema"], de_b64(d["clave"])
                return
        except (OSError, ValueError):
            pass
        self.rotar()

    def rotar(self):
        """Tema y clave nuevos (p. ej. si se perdió un móvil). Los dispositivos tendrán que volver a vincularse
        para encontrar el PC desde fuera; en la WiFi siguen funcionando."""
        with self._lock:
            self.tema = "pilotopc_" + secrets.token_urlsafe(24)
            self.clave = secrets.token_bytes(32)
            self.ultimo = None
            self.archivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.archivo.with_suffix(".tmp")
            tmp.write_text(json.dumps({"tema": self.tema, "clave": b64(self.clave), "creada": time.time()}),
                           encoding="utf-8")
            tmp.replace(self.archivo)

    def datos_qr(self) -> dict:
        return {"t": self.tema, "k": b64(self.clave), "s": self.servidor}

    def anunciar(self, datos: dict, forzar: bool = False, espera: float = 15) -> str:
        """Publica dónde está el PC si cambió algo (o si toca refrescar): «publicado», «igual» o «error»."""
        datos = {"v": 2, **datos}
        with self._lock:
            igual = self.ultimo == datos and time.time() - self.publicado < REPUBLICAR_CADA - 60
            if igual and not forzar:
                return "igual"
            try:
                publicar(self.servidor, self.tema, cifrar(self.clave, self.tema, {**datos, "ts": round(time.time())}),
                         espera=espera)
            except Exception as e:  # noqa: BLE001
                self.error = str(e)[:200]
                return "error"
            self.ultimo, self.publicado, self.error = datos, time.time(), None
            return "publicado"

    def toca_refrescar(self) -> bool:
        return bool(self.ultimo) and time.time() - self.publicado > REPUBLICAR_CADA


def leer_qr_lanzador(texto: str) -> dict | None:
    """«pilotopc://lanzador#<base64url JSON>» → {"t", "k" (bytes), "n", "s"} o None si no vale."""
    m = re.search(r"lanzador#([A-Za-z0-9_-]+)", str(texto or ""))
    if not m:
        return None
    try:
        d = json.loads(de_b64(m.group(1)).decode("utf-8"))
        clave = de_b64(d.get("k", ""))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return None
    if not isinstance(d, dict) or d.get("v") != 2 or not TEMA_VALIDO.match(str(d.get("t", ""))) or len(clave) != 32:
        return None
    return {"t": d["t"], "k": clave, "n": str(d.get("n") or "Navegador")[:60],
            "s": str(d.get("s") or SERVIDOR).rstrip("/")}
