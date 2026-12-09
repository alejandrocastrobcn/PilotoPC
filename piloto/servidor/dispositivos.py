"""Dispositivos vinculados (móviles y navegadores) y códigos de vinculación.

- Cada dispositivo recibe un token aleatorio de 256 bits al vincularse. En el PC solo se guarda su huella
  (SHA-256): aunque alguien leyera datos/dispositivos.json no podría entrar.
- Los códigos de vinculación (los del QR) son de un solo uso y caducan a los 5 minutos.
- Los navegadores de otros PC piden además el PIN de PilotoPC en cada sesión (2.º factor).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
from pathlib import Path

TIPOS = ("movil", "navegador")
SESION_PIN_HORAS = 12
TEMPORAL_HORAS = 12          # navegadores que no pidieron «recordar»: caducan tras 12 h sin usarse
ALFABETO_CORTO = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"   # sin 0/O, 1/I/L: se dicta y se escribe sin dudas


def normalizar_corto(texto: str) -> str:
    return "".join(c for c in str(texto or "").upper() if c in ALFABETO_CORTO)


def _huella(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Dispositivos:
    def __init__(self, archivo: Path):
        self.archivo = Path(archivo)
        self._lock = threading.RLock()
        self._lista: list[dict] = []
        self._por_huella: dict[str, dict] = {}
        self._codigos: dict[str, dict] = {}
        self._pin_ok: dict[str, float] = {}          # id de dispositivo -> válido hasta
        self._fallos_pin: dict[str, list[float]] = {}
        self._guardado = 0.0
        self.oyentes = []                             # funciones() cuando cambia la lista
        self.al_cambiar_ip = None                     # f(dispositivo, ip_anterior, ip_nueva)
        self._cargar()

    # ------------------------------------------------------------------ disco ----
    def _cargar(self):
        try:
            datos = json.loads(self.archivo.read_text(encoding="utf-8"))
            self._lista = [d for d in datos.get("dispositivos", []) if d.get("huella") and d.get("id")]
        except (OSError, ValueError):
            self._lista = []
        ahora = time.time()
        self._lista = [d for d in self._lista if not self._caducado(d, ahora)]
        self._por_huella = {d["huella"]: d for d in self._lista}

    @staticmethod
    def _caducado(d: dict, ahora: float) -> bool:
        return bool(d.get("temporal")) and ahora - d.get("ultimo_uso", 0) > TEMPORAL_HORAS * 3600

    def _guardar(self):
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.archivo.with_suffix(".tmp")
        tmp.write_text(json.dumps({"dispositivos": self._lista}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.archivo)
        self._guardado = time.time()

    def _avisar(self):
        for f in list(self.oyentes):
            try:
                f()
            except Exception:
                pass

    # ------------------------------------------------------------- vincular ----
    def nuevo_codigo(self, tipo: str = "movil", minutos: float = 5, nombre_sugerido: str = "") -> dict:
        with self._lock:
            ahora = time.time()
            self._codigos = {c: v for c, v in self._codigos.items() if v["caduca"] > ahora}
            codigo = secrets.token_urlsafe(18)
            # además, uno corto para escribirlo a mano (p. ej. en el navegador de otro PC): 31^8 ≈ 2^40
            corto = "".join(secrets.choice(ALFABETO_CORTO) for _ in range(8))
            self._codigos[codigo] = {"tipo": tipo if tipo in TIPOS else "movil", "caduca": ahora + minutos * 60,
                                     "nombre": nombre_sugerido, "corto": corto}
            return {"codigo": codigo, "corto": f"{corto[:4]}-{corto[4:]}", "caduca": ahora + minutos * 60,
                    "tipo": self._codigos[codigo]["tipo"]}

    def canjear(self, codigo: str, nombre: str = "", ip: str = "", modelo: str = "",
                temporal: bool = False) -> tuple[dict, str] | None:
        """Cambia un código válido por un dispositivo nuevo. Devuelve (dispositivo, token) o None."""
        with self._lock:
            codigo = str(codigo or "")
            if codigo not in self._codigos:              # ¿lo han escrito a mano (código corto)?
                corto = normalizar_corto(codigo)
                if len(corto) == 8:
                    codigo = next((c for c, v in self._codigos.items()
                                   if hmac.compare_digest(v.get("corto", ""), corto)), codigo)
            info = self._codigos.pop(codigo, None)
            if not info or info["caduca"] < time.time():
                return None
            token = secrets.token_urlsafe(32)
            ahora = time.time()
            d = {"id": secrets.token_hex(6), "huella": _huella(token), "tipo": info["tipo"],
                 "nombre": (str(nombre).strip() or info.get("nombre") or
                            ("Móvil" if info["tipo"] == "movil" else "Navegador"))[:60],
                 "modelo": str(modelo)[:80], "creado": ahora, "ultimo_uso": ahora, "ultima_ip": ip}
            if temporal and info["tipo"] == "navegador":
                d["temporal"] = True
            self._lista.append(d)
            self._por_huella[d["huella"]] = d
            self._guardar()
        self._avisar()
        return self.publico(d), token

    # ----------------------------------------------------------- comprobar ----
    def comprobar(self, token: str | None, ip: str = "") -> dict | None:
        if not token or len(token) > 200:
            return None
        d = self._por_huella.get(_huella(token))
        if d is None:
            return None
        ahora = time.time()
        if self._caducado(d, ahora):
            self.revocar(d["id"])
            return None
        anterior = d.get("ultima_ip", "")
        if ahora - d.get("ultimo_uso", 0) > 60 or (ip and ip != anterior):
            with self._lock:
                d["ultimo_uso"], d["ultima_ip"] = ahora, ip or anterior
                if ahora - self._guardado > 30 or (ip and ip != anterior):
                    self._guardar()
            if ip and ip != anterior and self.al_cambiar_ip:
                try:
                    self.al_cambiar_ip(d, anterior, ip)
                except Exception:  # noqa: BLE001
                    pass
        return d

    def necesita_pin(self, d: dict) -> bool:
        return d.get("tipo") == "navegador" and self._pin_ok.get(d["id"], 0) < time.time()

    def validar_pin(self, d: dict, pin: str, pin_correcto: str) -> tuple[bool, str]:
        """2.º factor de los navegadores. 5 fallos en 10 min = espera; 20 fallos = se desvincula."""
        with self._lock:
            ahora = time.time()
            fallos = [t for t in self._fallos_pin.get(d["id"], []) if ahora - t < 600]
            if len(fallos) >= 5 and ahora - fallos[-1] < 60:
                return False, "Demasiados intentos. Espera un minuto."
            if pin and pin_correcto and hmac.compare_digest(str(pin), str(pin_correcto)):
                self._fallos_pin.pop(d["id"], None)
                self._pin_ok[d["id"]] = ahora + SESION_PIN_HORAS * 3600
                return True, ""
            fallos.append(ahora)
            self._fallos_pin[d["id"]] = fallos
            total = d.get("fallos_pin", 0) + 1
            d["fallos_pin"] = total
            if total >= 20:
                self.revocar(d["id"])
                return False, "Demasiados PIN incorrectos: este navegador se ha desvinculado."
            return False, "PIN incorrecto"

    # -------------------------------------------------------------- gestión ----
    @staticmethod
    def publico(d: dict) -> dict:
        return {k: d.get(k) for k in ("id", "tipo", "nombre", "modelo", "creado", "ultimo_uso", "ultima_ip",
                                      "temporal")}

    def buscar(self, id_: str) -> dict | None:
        return next((x for x in self._lista if x["id"] == id_), None)

    def lista(self) -> list[dict]:
        with self._lock:
            return [self.publico(d) for d in sorted(self._lista, key=lambda x: -x.get("ultimo_uso", 0))]

    def revocar(self, id_: str) -> bool:
        with self._lock:
            d = next((x for x in self._lista if x["id"] == id_), None)
            if not d:
                return False
            self._lista.remove(d)
            self._por_huella.pop(d["huella"], None)
            self._pin_ok.pop(id_, None)
            self._guardar()
        self._avisar()
        return True

    def revocar_todos(self) -> int:
        with self._lock:
            n = len(self._lista)
            self._lista, self._por_huella, self._pin_ok = [], {}, {}
            self._guardar()
        if n:
            self._avisar()
        return n

    def renombrar(self, id_: str, nombre: str) -> bool:
        with self._lock:
            d = next((x for x in self._lista if x["id"] == id_), None)
            if not d or not str(nombre).strip():
                return False
            d["nombre"] = str(nombre).strip()[:60]
            self._guardar()
        self._avisar()
        return True

    def hay_vinculados(self) -> bool:
        return bool(self._lista)
