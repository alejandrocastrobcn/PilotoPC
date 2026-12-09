"""Agente de navegador: controla Chromium/Chrome/Edge con Playwright.

Lee la página como una lista numerada de elementos (botones, enlaces,
campos...), así funciona incluso con modelos solo-texto y es mucho más
fiable y rápido que hacer clics por coordenadas.
"""
from __future__ import annotations

import io
import re

from PIL import Image, ImageDraw, ImageFont

from .agente_base import AgenteBase
from .config import CARPETA_PERFIL
from .util import a_entero, a_float

ACCIONES = ["ir", "click", "escribir", "tecla", "seleccionar", "scroll", "atras", "esperar",
            "pestana", "nueva_pestana", "anotar", "terminar", "fallar"]

ESQUEMA = {
    "type": "object",
    "properties": {
        "pensamiento": {"type": "string"},
        "accion": {"type": "string", "enum": ACCIONES},
        "id": {"type": "integer"},
        "url": {"type": "string"},
        "texto": {"type": "string"},
        "enter": {"type": "boolean"},
        "teclas": {"type": "string"},
        "direccion": {"type": "string", "enum": ["abajo", "arriba"]},
        "segundos": {"type": "number"},
        "numero": {"type": "integer"},
        "resultado": {"type": "string"},
    },
    "required": ["pensamiento", "accion"],
}

SISTEMA = """Eres PilotoPC, un agente que maneja un navegador web para cumplir la tarea del usuario.
En cada paso recibes la URL, el texto visible y una lista numerada de ELEMENTOS interactivos de la página, como:
  [12] button "Aceptar"      [13] input(text) "Buscar" valor=""      [14] a "Noticias" -> /news
Eliges UNA acción y verás el resultado en el siguiente paso.

Responde SOLO con un JSON con "pensamiento" (breve) y "accion" con sus parámetros:
- ir: {{"url"}}                         abre una dirección
- click: {{"id"}}                       pulsa el elemento con ese número
- escribir: {{"id","texto","enter"}}    rellena un campo (enter=true para enviar con Intro)
- tecla: {{"teclas"}}                   ej. "Enter", "Escape", "Tab", "Control+a", "PageDown"
- seleccionar: {{"id","texto"}}         elige una opción de un desplegable <select>
- scroll: {{"direccion":"abajo|arriba"}}
- atras: {{}}                           página anterior
- esperar: {{"segundos"}}
- pestana: {{"numero"}}                 cambia a la pestaña N (empieza en 1)
- nueva_pestana: {{"url"}}
- anotar: {{"texto"}}                   guarda un dato que el usuario quiere obtener
- terminar: {{"resultado"}}             cuando la tarea esté COMPLETA (resume lo hecho y los datos pedidos)
- fallar: {{"resultado"}}               si es imposible (explica por qué)

Consejos:
- Usa SOLO números de la lista actual: cambian cada vez que la página cambia.
- Si algo no está en la lista, haz scroll o busca otra forma. Acepta o cierra avisos de cookies si estorban.
- Para BUSCAR en Google (o cualquier buscador): usa "escribir" en el cuadro de búsqueda con el texto y "enter": true.
  No escribas la búsqueda en la barra de direcciones. Después lee los resultados y termina con el dato pedido.
- Si te piden repetir algo varias veces en la misma tarea, lleva la cuenta en "pensamiento".
- No hagas compras, pagos, ni publiques/borres nada salvo que la tarea lo pida explícitamente.
- Si una web pide iniciar sesión y no tienes los datos, usa "fallar" explicando que el usuario debe iniciar sesión una vez a mano
  (la sesión se guarda para las siguientes veces).{extra}"""

JS_OBSERVAR = r"""
(maxElementos) => {
  const SEL = 'a[href], button, input, textarea, select, summary, [role=button], [role=link], [role=checkbox],' +
              '[role=radio], [role=tab], [role=menuitem], [role=option], [role=switch], [role=combobox],' +
              '[role=textbox], [role=searchbox], [contenteditable=""], [contenteditable=true], [onclick]';
  document.querySelectorAll('[data-piloto-id]').forEach(e => e.removeAttribute('data-piloto-id'));
  const vw = window.innerWidth, vh = window.innerHeight;
  const limpia = s => (s || '').replace(/\s+/g, ' ').trim();
  const visible = (el, r) => {
    if (r.width < 2 || r.height < 2) return false;
    const st = getComputedStyle(el);
    return st.visibility !== 'hidden' && st.display !== 'none' && parseFloat(st.opacity || '1') > 0.05;
  };
  const enVista = [], fuera = [];
  for (const el of document.querySelectorAll(SEL)) {
    if (el.disabled || el.getAttribute('aria-hidden') === 'true') continue;
    if (el.tagName === 'INPUT' && el.type === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (!visible(el, r)) continue;
    const dentro = r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw;
    (dentro ? enVista : fuera).push([el, r, dentro]);
  }
  const lista = enVista.concat(fuera.slice(0, Math.max(0, maxElementos - enVista.length))).slice(0, maxElementos);
  const elementos = [];
  let id = 0;
  for (const [el, r, dentro] of lista) {
    id++;
    el.setAttribute('data-piloto-id', String(id));
    const tag = el.tagName.toLowerCase();
    let texto = limpia(el.getAttribute('aria-label') || el.innerText || el.getAttribute('title') || el.getAttribute('alt') || '');
    if (!texto) { const img = el.querySelector('img[alt]'); if (img) texto = limpia(img.alt); }
    if (!texto && (tag === 'input' || tag === 'textarea')) {
      texto = limpia(el.getAttribute('placeholder') || el.getAttribute('name') || '');
      if (!texto && el.id) { const lab = document.querySelector('label[for="' + el.id + '"]'); if (lab) texto = limpia(lab.innerText); }
    }
    const e = {id, tag, tipo: el.getAttribute('type') || el.getAttribute('role') || '', texto: texto.slice(0, 90), dentro,
               x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height)};
    const href = el.getAttribute('href');
    if (href && !href.startsWith('javascript')) e.href = href.slice(0, 80);
    if ((tag === 'input' || tag === 'textarea') && !['submit', 'button', 'checkbox', 'radio'].includes(el.type)) e.valor = String(el.value || '').slice(0, 50);
    if (el.type === 'checkbox' || el.type === 'radio') e.marcado = !!el.checked;
    if (tag === 'select') e.opciones = Array.from(el.options).slice(0, 15).map(o => limpia(o.text).slice(0, 40));
    elementos.push(e);
  }
  // Texto visible en pantalla
  let texto = '';
  const walker = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
  let nodo;
  while ((nodo = walker.nextNode()) && texto.length < 3500) {
    const t = limpia(nodo.textContent);
    if (!t) continue;
    const p = nodo.parentElement;
    if (!p || ['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(p.tagName)) continue;
    const r = p.getBoundingClientRect();
    if (r.bottom < 0 || r.top > vh || r.width === 0) continue;
    texto += t + ' | ';
  }
  const alto = document.documentElement.scrollHeight;
  return {elementos, texto, scrollY: Math.round(window.scrollY), alto, vh, vw};
}
"""

# Avisos de cookies (p. ej. «Antes de ir a Google»): se cierran solos para que no tapen la página.
# Solo se pulsa un botón con uno de estos textos EXACTOS y que esté dentro de un aviso que hable de cookies.
JS_COOKIES = r"""
() => {
  const RECHAZAR = ['rechazar todo', 'rechazar todas', 'rechazar', 'reject all', 'decline all', 'denegar',
                    'solo necesarias', 'solo las necesarias', 'only necessary', 'necessary only', 'no aceptar'];
  const ACEPTAR = ['aceptar todo', 'aceptar todas', 'aceptar y cerrar', 'aceptar y continuar', 'aceptar', 'acepto',
                   'accept all', 'accept', 'i agree', 'agree', 'permitir todas', 'allow all'];
  const AVISO = /cookie|consentimiento|consent|antes de ir a google|before you continue/i;
  const textoDe = b => (b.innerText || b.value || b.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const enAviso = b => {
    for (let n = b.parentElement, i = 0; n && i < 10; n = n.parentElement, i++) {
      const t = n.innerText || '';
      if (t.length > 6000) return false;
      if (AVISO.test(t)) return true;
    }
    return false;
  };
  const botones = [...document.querySelectorAll('button, [role=button], input[type=submit], input[type=button], a')]
    .filter(b => { const r = b.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
  for (const lista of [RECHAZAR, ACEPTAR]) {
    for (const palabra of lista) {
      const b = botones.find(b => textoDe(b) === palabra && enAviso(b));
      if (b) { b.click(); return textoDe(b); }
    }
  }
  return '';
}
"""

# Envía el formulario de un <textarea> (Intro ahí solo añade un salto de línea si la web no lo gestiona).
JS_ENVIAR = """(el) => {
  if (el.tagName !== 'TEXTAREA') return false;
  const f = el.form || el.closest('form');
  if (!f || !f.getAttribute('action')) return false;
  el.value = el.value.replace(/[\\r\\n]+$/, '');
  if (f.requestSubmit) f.requestSubmit(); else f.submit();
  return true;
}"""

# Webs que se pueden abrir directamente si la tarea las nombra y el navegador está en blanco.
WEBS = {
    "google maps": "https://www.google.com/maps", "google": "https://www.google.com",
    "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "wikipedia": "https://es.wikipedia.org",
    "amazon": "https://www.amazon.es", "facebook": "https://www.facebook.com", "instagram": "https://www.instagram.com",
    "tiktok": "https://www.tiktok.com", "twitch": "https://www.twitch.tv", "reddit": "https://www.reddit.com",
    "github": "https://github.com", "netflix": "https://www.netflix.com", "spotify": "https://open.spotify.com",
    "chatgpt": "https://chatgpt.com", "wallapop": "https://es.wallapop.com", "linkedin": "https://www.linkedin.com",
    "twitter": "https://x.com", "outlook": "https://outlook.live.com", "hotmail": "https://outlook.live.com",
    "bing": "https://www.bing.com", "duckduckgo": "https://duckduckgo.com",
}
_RE_DOMINIO = re.compile(r"(?<![@\w.])((?:https?://)?(?:[a-z0-9-]+\.)+(?:com|es|net|org|io|dev|ai|tv|gg|co|app|me|"
                         r"info|eu|cat|fr|de|it|uk|pt|mx|ar)(?:/[^\s,;)]*)?)(?![\w.])", re.I)


def web_de_instruccion(texto: str) -> str | None:
    """La primera web que nombra la tarea («entra en Google…», «abre youtube.com…»), o None."""
    candidatos = []
    for m in _RE_DOMINIO.finditer(texto or ""):
        url = m.group(1)
        candidatos.append((m.start(), 0, url if "://" in url else "https://" + url))
    for nombre, url in WEBS.items():
        m = re.search(r"(?<![@\w.])" + re.escape(nombre) + r"\b", texto or "", re.I)
        if m:
            candidatos.append((m.start(), 1 if " " in nombre else 2, url))
    return min(candidatos)[2] if candidatos else None


TECLAS_PW = {"enter": "Enter", "intro": "Enter", "escape": "Escape", "esc": "Escape", "tab": "Tab",
             "tabulador": "Tab", "espacio": "Space", "space": "Space", "borrar": "Backspace",
             "retroceso": "Backspace", "backspace": "Backspace", "suprimir": "Delete", "delete": "Delete",
             "arriba": "ArrowUp", "abajo": "ArrowDown", "izquierda": "ArrowLeft", "derecha": "ArrowRight",
             "up": "ArrowUp", "down": "ArrowDown", "left": "ArrowLeft", "right": "ArrowRight",
             "avpag": "PageDown", "repag": "PageUp", "pagedown": "PageDown", "pageup": "PageUp",
             "inicio": "Home", "home": "Home", "fin": "End", "end": "End",
             "ctrl": "Control", "control": "Control", "mayus": "Shift", "shift": "Shift", "alt": "Alt"}


def _tecla_pw(combo: str) -> str:
    partes = [p.strip() for p in combo.replace(" + ", "+").split("+") if p.strip()]
    res = []
    for p in partes:
        bajo = p.lower()
        if bajo in TECLAS_PW:
            res.append(TECLAS_PW[bajo])
        elif len(p) == 1:
            res.append(p)
        else:
            res.append(p[0].upper() + p[1:])
    return "+".join(res)


class AgenteNavegador(AgenteBase):
    nombre = "navegador"

    def __init__(self, *a, url_inicial: str = "", **k):
        super().__init__(*a, **k)
        self.cn = self.cfg["navegador"]
        self.usa_vision = bool(self.cn.get("usar_captura"))
        self.max_pasos_defecto = int(self.cn.get("max_pasos", 40))
        self.url_inicial = url_inicial or self.cn.get("url_inicial", "")
        self.pw = self.contexto = self.navegador = self.pagina = None
        self._ultima_obs = None

    # --------------------------------------------------------- ciclo ----
    def preparar(self):
        from playwright.sync_api import sync_playwright
        self.log("🌐 Abriendo el navegador…")
        self.pw = sync_playwright().start()
        oculto = bool(self.cn.get("oculto"))
        kw = {"headless": oculto, "args": ["--start-maximized", "--disable-blink-features=AutomationControlled"]}
        canal = self.cn.get("canal", "chromium")
        if canal in ("chrome", "msedge"):
            kw["channel"] = canal
        if self.cn.get("ruta_ejecutable"):
            kw["executable_path"] = self.cn["ruta_ejecutable"]
        extra_ctx = {"viewport": {"width": 1366, "height": 850}} if oculto else {"no_viewport": True}
        extra_ctx["locale"] = "es-ES"
        if self.cn.get("perfil_persistente", True):
            perfil = CARPETA_PERFIL / canal
            perfil.mkdir(parents=True, exist_ok=True)
            self.contexto = self.pw.chromium.launch_persistent_context(str(perfil), **kw, **extra_ctx)
        else:
            self.navegador = self.pw.chromium.launch(**kw)
            self.contexto = self.navegador.new_context(**extra_ctx)
        self.contexto.on("page", self._nueva_pagina)
        self.pagina = self.contexto.pages[0] if self.contexto.pages else self.contexto.new_page()

    def _contexto(self) -> int:
        try:
            return int(self.cfg["llm"].get("contexto", 16384))
        except (TypeError, ValueError):
            return 16384

    def _max_elementos(self) -> int:
        """Cuántos elementos de la página se le enseñan a la IA: que quepan en su memoria (contexto)."""
        return 140 if self._contexto() >= 16000 else 70 if self._contexto() >= 8000 else 40

    def _nueva_pagina(self, p):
        self.pagina = p

    def cerrar(self):
        if self.cn.get("mantener_abierto") and not self.cn.get("oculto") and not self.simular:
            # Playwright cierra el navegador al terminar el proceso del agente;
            # si el usuario quiere verlo, lo dejamos abierto hasta que pulse detener.
            self.log("🌐 El navegador queda abierto; se cerrará al pulsar Detener o al cerrar PilotoPC.")
            try:
                while not self.parar.wait(0.5):
                    if not self.contexto.pages:
                        break
            except Exception:
                pass
        for obj in (self.contexto, self.navegador):
            try:
                if obj:
                    obj.close()
            except Exception:
                pass
        try:
            if self.pw:
                self.pw.stop()
        except Exception:
            pass

    def inicio_tarea(self, instruccion):
        if self.url_inicial:
            self._ir(self.url_inicial)
            return
        p = self._pagina_activa()
        if p.url in ("", "about:blank", "chrome://newtab/", "chrome://new-tab-page/"):
            url = web_de_instruccion(instruccion)
            if url:
                self.log(f"🌐 Abro {url} directamente (lo dice la tarea).")
                try:
                    self._ir(url)
                except Exception as e:  # noqa: BLE001 — si falla, que lo intente la IA
                    self.log(f"⚠ No pude abrir {url}: {str(e).splitlines()[0][:120]}", "aviso")

    # ------------------------------------------------------ prompt ----
    def prompt_sistema(self) -> str:
        extra = ""
        if self.usa_vision:
            extra = ("\nTambién recibes una CAPTURA de la página con los números de los elementos dibujados "
                     "en recuadros rojos; úsala para orientarte, pero responde con el número (id).")
        return SISTEMA.format(extra=extra)

    def esquema(self) -> dict:
        return ESQUEMA

    def _pagina_activa(self):
        if self.pagina is None or self.pagina.is_closed():
            abiertas = [p for p in self.contexto.pages if not p.is_closed()]
            self.pagina = abiertas[-1] if abiertas else self.contexto.new_page()
        return self.pagina

    def _quitar_cookies(self, p) -> bool:
        if self.simular or not self.cn.get("cerrar_cookies", True):
            return False
        for marco in p.frames:
            try:
                boton = marco.evaluate(JS_COOKIES)
            except Exception:
                continue
            if boton:
                self.log(f"🍪 Aviso de cookies cerrado («{boton}»).")
                self.esperar(1.2)
                try:
                    p.wait_for_load_state("domcontentloaded", timeout=8000)
                except Exception:
                    pass
                return True
        return False

    def observar(self):
        p = self._pagina_activa()
        try:
            p.wait_for_load_state("domcontentloaded", timeout=8000)
        except Exception:
            pass
        if self._quitar_cookies(p):
            p = self._pagina_activa()
        datos = None
        for _ in range(3):
            try:
                datos = p.evaluate(JS_OBSERVAR, self._max_elementos())
                break
            except Exception:
                self.esperar(0.8)  # navegación en curso
        if datos is None:
            datos = {"elementos": [], "texto": "", "scrollY": 0, "alto": 0, "vh": 0, "vw": 0}
        self._ultima_obs = datos
        pestanas = [pp for pp in self.contexto.pages if not pp.is_closed()]
        try:
            titulo = p.title()
        except Exception:
            titulo = ""
        lineas = [f"URL: {p.url}", f"Título: {titulo}"]
        if len(pestanas) > 1:
            lineas.append("Pestañas: " + " | ".join(
                f"{i + 1}{'*' if pp == p else ''}: {pp.url[:60]}" for i, pp in enumerate(pestanas)))
        if datos["alto"]:
            pct = min(100, round((datos["scrollY"] + datos["vh"]) * 100 / max(1, datos["alto"])))
            lineas.append(f"Desplazamiento: viendo hasta el {pct}% de la página")
        lineas.append("\nTEXTO VISIBLE:\n" + (datos["texto"][:3500 if self._contexto() >= 16000 else 2000]
                                               or "(vacío)"))
        lineas.append("\nELEMENTOS:")
        for e in datos["elementos"]:
            s = f"[{e['id']}] {e['tag']}"
            if e.get("tipo"):
                s += f"({e['tipo']})"
            if e.get("texto"):
                s += f' "{e["texto"]}"'
            if "valor" in e:
                s += f' valor="{e["valor"]}"'
            if "marcado" in e:
                s += " ✔" if e["marcado"] else " ☐"
            if e.get("opciones"):
                s += " opciones=" + "/".join(e["opciones"])
            if e.get("href"):
                s += f" -> {e['href']}"
            if not e.get("dentro"):
                s += "  (fuera de vista)"
            lineas.append(s)
        if not datos["elementos"]:
            lineas.append("(no hay elementos interactivos)")
        imagenes = []
        if self.usa_vision:
            try:
                img = Image.open(io.BytesIO(p.screenshot(type="jpeg", quality=70))).convert("RGB")
                escala = img.width / max(1, datos.get("vw") or img.width)
                d = ImageDraw.Draw(img)
                try:
                    fuente = ImageFont.load_default(size=13)
                except TypeError:  # Pillow antiguo
                    fuente = ImageFont.load_default()
                for e in datos["elementos"]:
                    if not e.get("dentro"):
                        continue
                    x, y, w, h = (v * escala for v in (e["x"], e["y"], e["w"], e["h"]))
                    d.rectangle([x, y, x + w, y + h], outline=(255, 0, 0), width=2)
                    ancho = 6 + 8 * len(str(e["id"]))
                    ey = y - 15 if y >= 15 else y  # etiqueta encima del elemento para no taparlo
                    d.rectangle([x, ey, x + ancho, ey + 15], fill=(220, 0, 0))
                    d.text((x + 3, ey + 1), str(e["id"]), fill=(255, 255, 255), font=fuente)
                if img.width > 1280:
                    img = img.resize((1280, round(img.height * 1280 / img.width)))
                imagenes.append(img)
            except Exception as ex:
                self.log(f"   (no se pudo capturar la página: {ex})", "aviso")
        return "\n".join(lineas), imagenes

    # ---------------------------------------------------- acciones ----
    def _elemento(self, d):
        i = a_entero(d.get("id"))
        if i is None:
            raise ValueError("falta 'id' del elemento")
        loc = self._pagina_activa().locator(f'[data-piloto-id="{i}"]').first
        if loc.count() == 0:
            raise ValueError(f"no existe el elemento [{i}] (la página ha cambiado: usa la lista nueva)")
        return loc

    def _ir(self, url: str):
        url = url.strip()
        if not url:
            raise ValueError("falta 'url'")
        if "://" not in url and not url.startswith("about:"):
            url = "https://" + url
        self._pagina_activa().goto(url, wait_until="domcontentloaded", timeout=30000)

    def _asegurar_envio(self, p, loc, url_antes: str):
        """Si Intro en un cuadro multilínea (como el buscador de Google) no envió nada,
        envía su formulario directamente."""
        self.esperar(1.2)
        if p.url != url_antes:
            return
        try:
            enviado = loc.evaluate(JS_ENVIAR, timeout=3000)
        except Exception:
            return  # la página ya está cambiando: el Intro sí funcionó
        if enviado:
            self.log("   ↩ Intro no envió la búsqueda; la envío directamente.")

    def ejecutar_accion(self, accion: str, d: dict) -> str:
        p = self._pagina_activa()
        if accion == "ir":
            self._ir(str(d.get("url") or d.get("texto") or ""))
        elif accion == "click":
            loc = self._elemento(d)
            if not self.simular:
                try:
                    loc.click(timeout=6000)
                except Exception:
                    loc.scroll_into_view_if_needed(timeout=3000)
                    loc.click(timeout=6000, force=True)
        elif accion == "escribir":
            loc = self._elemento(d)
            texto = str(d.get("texto") or "")
            if not self.simular:
                try:
                    loc.fill(texto, timeout=6000)
                except Exception:  # elementos contenteditable o raros
                    loc.click(timeout=6000)
                    p.keyboard.press("Control+a")
                    p.keyboard.type(texto, delay=20)
                if d.get("enter"):
                    antes = p.url
                    loc.press("Enter")
                    self._asegurar_envio(p, loc, antes)
        elif accion == "tecla":
            if not self.simular:
                p.keyboard.press(_tecla_pw(str(d.get("teclas") or d.get("texto") or "Enter")))
        elif accion == "seleccionar":
            loc = self._elemento(d)
            if not self.simular:
                opcion = str(d.get("texto") or "")
                try:
                    loc.select_option(label=opcion, timeout=5000)
                except Exception:
                    loc.select_option(opcion, timeout=5000)
        elif accion == "scroll":
            arriba = str(d.get("direccion", "abajo")).lower().startswith("arr")
            alto = (self._ultima_obs or {}).get("vh") or 700
            p.mouse.wheel(0, -alto * 0.8 if arriba else alto * 0.8)
        elif accion == "atras":
            p.go_back(timeout=15000)
        elif accion == "esperar":
            self.esperar(min(a_float(d.get("segundos"), 2.0), 60.0))
            return "esperado"
        elif accion == "pestana":
            n = a_entero(d.get("numero"), 1)
            abiertas = [pp for pp in self.contexto.pages if not pp.is_closed()]
            if not 1 <= n <= len(abiertas):
                raise ValueError(f"solo hay {len(abiertas)} pestañas")
            self.pagina = abiertas[n - 1]
            self.pagina.bring_to_front()
        elif accion == "nueva_pestana":
            self.pagina = self.contexto.new_page()
            if d.get("url"):
                self._ir(str(d["url"]))
        else:
            raise ValueError(f"acción desconocida '{accion}'. Usa una de: {', '.join(ACCIONES)}")
        self.esperar(0.6)
        try:
            self._pagina_activa().wait_for_load_state("domcontentloaded", timeout=8000)
        except Exception:
            pass
        return "hecho"
