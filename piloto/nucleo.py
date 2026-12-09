"""Núcleo de la app: ejecuta trabajos (con repeticiones), gestiona la parada y
el bot de Minecraft. Lo usan la ventana del PC, la línea de comandos y el
control remoto del móvil."""
from __future__ import annotations

import threading
import time
import traceback
from datetime import datetime

from . import config, tareas
from .agente_base import Detenido, TareaCancelada
from .config import CARPETA_REGISTROS, CARPETA_RESULTADOS
from .llm import ClienteLLM, ErrorLLM, _modelo_en_lista, asegurar_ollama, version_rapida
from .util import Registro

MODOS = {"escritorio": "Escritorio", "navegador": "Navegador", "minecraft": "Minecraft"}


class Nucleo:
    def __init__(self):
        config.asegurar_carpetas()
        self.cfg = config.cargar()
        self.registro = Registro(archivo=CARPETA_REGISTROS / f"{datetime.now():%Y-%m-%d}.log")
        self.tareas = tareas.cargar()
        self.parar = threading.Event()
        self.hilo: threading.Thread | None = None
        self.trabajo: dict | None = None
        self.puente = None
        self._puente_cfg = None
        self.oyentes_estado = []          # funciones(ocupado: bool) -> se llaman desde otro hilo
        self.oyentes_config = []          # funciones() cuando el núcleo cambia la configuración solo
        self.oyentes_evento = []          # funciones(evento: dict): avisos para la interfaz (modelo, fin de tarea…)
        self.estado_modelo = {"ok": None, "texto": "Comprobando el modelo…", "descargando": False}
        self._auto_descarga_hecha = False
        self._ultimo_exito = None
        self.ultimo_resultado: str = ""
        self.remoto = None     # 1.x (se quitará con la ventana vieja)
        self.servidor = None   # 2.0: lo pone el Servidor al crearse
        self.progreso: dict = {}   # paso actual de la tarea en marcha (para la interfaz)
        self.bloqueo: str | None = None   # texto si ahora mismo no se pueden lanzar tareas (p. ej. actualizando)
        self.diagnosticando = False
        self._teclado = None
        self._cambiando_modelo = False

    # ------------------------------------------------------------ util ----
    def log(self, mensaje, nivel="info"):
        self.registro(mensaje, nivel)

    @property
    def ocupado(self) -> bool:
        return self.hilo is not None and self.hilo.is_alive()

    def guardar_config(self):
        config.guardar(self.cfg)

    def guardar_tareas(self):
        tareas.guardar(self.tareas)

    def cliente_llm(self) -> ClienteLLM:
        return ClienteLLM(self.cfg["llm"], self.log, self.parar, al_problema=self.problema_ia)

    def emitir(self, evento: dict):
        """Avisa a la interfaz (PC, móvil, navegador) de algo que ha pasado."""
        for f in list(self.oyentes_evento):
            try:
                f(evento)
            except Exception:
                pass

    def estado(self) -> dict:
        """Resumen para la interfaz."""
        t = self.trabajo or {}
        return {
            # al terminar, el hilo sigue vivo un instante (cerrando el navegador…) pero el trabajo ya no existe
            "ocupado": self.ocupado and self.trabajo is not None,
            "trabajo": {"modo": t.get("modo"), "instruccion": t.get("instruccion"), "origen": t.get("origen", "pc"),
                        "repeticiones": t.get("repeticiones"), "inicio": t.get("inicio")} if t else None,
            "modelo": {**self.estado_modelo, "nombre": self.cfg["llm"].get("modelo")},
            "diagnosticando": self.diagnosticando,
            "bloqueo": self.bloqueo,
            "ultimo_resultado": self.ultimo_resultado,
            "ultimo_exito": self._ultimo_exito,
            "progreso": self.progreso if self.trabajo else None,
        }

    # ------------------------------------------------------------ modelo de IA ----
    def comprobar_modelo(self, auto_descargar: bool = True) -> dict:
        """Enciende el motor si hace falta y mira si el modelo está listo (bloquea: llámalo en un hilo)."""
        self.estado_modelo = {**self.estado_modelo, "ok": None, "texto": "Comprobando el modelo…"}
        self.emitir({"t": "modelo", **self.estado_modelo})
        try:
            asegurar_ollama(self.cfg["llm"], self.log)
            ok, msg = self.cliente_llm().comprobar()
        except Exception as e:  # noqa: BLE001
            ok, msg = False, f"Error comprobando el modelo: {e}"
        self.estado_modelo = {**self.estado_modelo, "ok": ok, "texto": msg}
        self.emitir({"t": "modelo", **self.estado_modelo})
        if not ok and msg.startswith("Falta descargar") and auto_descargar and not self._auto_descarga_hecha:
            self._auto_descarga_hecha = True  # la primera vez lo descarga solo
            self.log("⬇ Falta el modelo de IA: lo descargo automáticamente (solo esta vez).", "aviso")
            threading.Thread(target=self.descargar_modelos, daemon=True).start()
        elif not ok and "no responde" in msg:
            self.log("ℹ No arranca el motor de IA. En Ajustes › Diagnóstico pulsa «Revisar ahora»; si sigue igual, "
                     "vuelve a ejecutar INSTALAR.bat (lo instala solo).", "aviso")
        return self.estado_modelo

    def descargar_modelos(self, nombres: list[str] | None = None) -> bool:
        """Descarga los modelos configurados (o los indicados) mostrando el progreso. Bloquea."""
        if self.estado_modelo.get("descargando"):
            return False
        llm = self.cfg["llm"]
        modelos = nombres or [m for m in dict.fromkeys([llm.get("modelo"), llm.get("modelo_texto")]) if m]
        self.estado_modelo = {**self.estado_modelo, "descargando": True}
        self.emitir({"t": "modelo", **self.estado_modelo})
        ok = True
        try:
            cliente = self.cliente_llm()
            for m in modelos:
                self.log(f"⬇ Descargando {m} (puede tardar varios minutos)…")
                ultimo = [-1]

                def avance(pct, total, m=m, ultimo=ultimo):
                    if pct != ultimo[0]:
                        ultimo[0] = pct
                        self.estado_modelo = {**self.estado_modelo, "progreso": {"modelo": m, "pct": pct,
                                                                                 "gb": round(total / 1e9, 1)}}
                        self.emitir({"t": "modelo", **self.estado_modelo})
                cliente.descargar_modelo(m, al_avance=avance)
            self.log("✅ Modelo descargado.", "resultado")
        except ErrorLLM as e:
            ok = False
            self.log(f"❌ {e}", "error")
        finally:
            self.estado_modelo = {**self.estado_modelo, "descargando": False, "progreso": None}
        self.comprobar_modelo(auto_descargar=False)
        return ok

    # --------------------------------------------------------------- Minecraft ----
    def detectar_lan(self) -> list[dict]:
        """Busca mundos de Minecraft abiertos en LAN (4 s) y apunta el primero. Bloquea."""
        from .agente_minecraft import detectar_lan
        self.log("🔍 Buscando mundos abiertos en LAN (4 s)… Abre tu mundo: Esc → «Abrir en LAN».")
        try:
            mundos = detectar_lan()
        except OSError as e:
            self.log(f"❌ No se pudo escuchar la red local: {e}", "error")
            return []
        if not mundos:
            self.log("No encontré ningún mundo LAN. ¿Está abierto con «Abrir en LAN»?", "aviso")
            return []
        m = mundos[0]
        self.cfg["minecraft"]["host"], self.cfg["minecraft"]["puerto"] = m["host"], m["puerto"]
        self._config_cambiada()
        self.log(f"✅ Mundo encontrado: «{m['mundo']}» en {m['host']}:{m['puerto']}", "resultado")
        return mundos

    def _config_cambiada(self):
        """El núcleo cambió un ajuste solo: guardarlo y avisar a la ventana."""
        self.guardar_config()
        for f in list(self.oyentes_config):
            try:
                f()
            except Exception:
                pass

    # ------------------------------------------- arreglos automáticos de la IA ----
    def problema_ia(self, tipo: str, datos: dict):
        """La IA va lenta por algo que PilotoPC puede arreglar solo (lo detectan ClienteLLM o 🩺)."""
        llm = self.cfg["llm"]
        if tipo == "cpu":
            if int(llm.get("contexto", 16384)) > 8192:
                llm["contexto"] = 8192
                self._config_cambiada()
                self.log("🔧 Arreglado: bajo la memoria de trabajo de la IA (contexto) de 16384 a 8192 para que "
                         "quepa entera en la gráfica. Se nota desde el siguiente paso.", "resultado")
            else:
                self.log("💡 Para que vaya más rápida: cierra juegos o programas que usen la gráfica, o elige en "
                         "Ajustes un modelo más pequeño (p. ej. qwen3-vl:2b-instruct).", "aviso")
        elif tipo == "razona":
            self._pasar_a_version_rapida(datos.get("modelo") or llm.get("modelo", ""))

    def _pasar_a_version_rapida(self, modelo: str):
        rapido = version_rapida(modelo)
        if not rapido:
            self.log("💡 Elige en Ajustes un modelo que no razone antes de responder (los «instruct») "
                     "para que vaya más rápido.", "aviso")
            return
        if self._cambiando_modelo:
            return
        self._cambiando_modelo = True

        def trabajar():
            try:
                cl = ClienteLLM(self.cfg["llm"], self.log)
                try:
                    instalados = cl.listar_modelos()
                except ErrorLLM:
                    instalados = []
                if not _modelo_en_lista(rapido, instalados):
                    self.log(f"⬇ Descargo «{rapido}», la versión que responde directamente (solo esta vez; "
                             "puedes seguir usando PilotoPC mientras).")
                    cl.descargar_modelo(rapido)
                llm = self.cfg["llm"]
                for clave in ("modelo", "modelo_texto"):
                    if llm.get(clave) == modelo:
                        llm[clave] = rapido
                self._config_cambiada()
                self.log(f"✅ Arreglado: ahora uso «{rapido}» en lugar de «{modelo}». Responde sin razonar "
                         "antes, mucho más rápido.", "resultado")
            except Exception as e:  # noqa: BLE001
                self.log(f"⚠ No pude cambiar a «{rapido}»: {e}", "aviso")
            finally:
                self._cambiando_modelo = False

        threading.Thread(target=trabajar, daemon=True).start()

    def obtener_puente(self):
        from .agente_minecraft import PuenteBot
        clave = repr(sorted(self.cfg["minecraft"].items()))
        if self.puente is not None and clave != self._puente_cfg:
            self.log("⛏ La configuración de Minecraft cambió: reiniciando el bot…")
            self.puente.detener()
            self.puente = None
        if self.puente is None:
            self.puente = PuenteBot(self.cfg["minecraft"], self.log)
            self._puente_cfg = clave
        return self.puente

    def desconectar_bot(self):
        if self.puente:
            self.puente.detener()
            self.puente = None
            self.log("⛏ Bot desconectado.")

    def _avisar(self, ocupado: bool):
        for f in list(self.oyentes_estado):
            try:
                f(ocupado)
            except Exception:
                pass

    # ------------------------------------------------------- ejecución ----
    def ejecutar(self, trabajo: dict) -> str | None:
        """Lanza un trabajo en segundo plano. Devuelve un error o None."""
        if self.ocupado:
            return "Ya hay una tarea en marcha. Detenla primero."
        if self.bloqueo:
            return self.bloqueo
        modo = trabajo.get("modo")
        if modo not in MODOS:
            return f"Modo desconocido: {modo}"
        if not str(trabajo.get("instruccion", "")).strip() and not trabajo.get("escuchar"):
            return "Escribe una instrucción."
        self.parar.clear()
        self.trabajo = dict(trabajo)
        self.trabajo.setdefault("origen", "pc")
        self.trabajo["inicio"] = time.time()
        self._ultimo_exito = None
        self.hilo = threading.Thread(target=self._correr, args=(self.trabajo,), daemon=True)
        self.hilo.start()
        self._avisar(True)
        return None

    def diagnosticar(self) -> str | None:
        """🩺 Comprueba todo en segundo plano (resultados en el registro). Devuelve un error o None."""
        if self.diagnosticando:
            return "Ya estoy comprobando, espera unos segundos."
        if self.ocupado:
            return "Espera a que termine la tarea en marcha."
        self.diagnosticando = True

        def correr():
            from .diagnostico import comprobar_todo
            try:
                comprobar_todo(self.cfg, self, self.log)
            finally:
                self.diagnosticando = False

        threading.Thread(target=correr, daemon=True).start()
        return None

    def ejecutar_tarea_guardada(self, nombre: str, **cambios) -> str | None:
        t = tareas.buscar(self.tareas, nombre)
        if not t:
            return f"No existe la tarea «{nombre}»."
        trabajo = {**t, **cambios}
        if t.get("url_inicial"):
            trabajo["url_inicial"] = t["url_inicial"]
        return self.ejecutar(trabajo)

    def detener(self):
        if not self.ocupado:
            return
        self.log("■ Deteniendo…", "aviso")
        self.parar.set()
        if self.puente:
            self.puente.parar()

    def esperar_fin(self, timeout=None):
        if self.hilo:
            self.hilo.join(timeout)

    def _tecla_parar(self):
        nombre = str(self.cfg["general"].get("tecla_parar", "f12")).lower()
        try:
            from pynput import keyboard
        except Exception:
            return
        objetivo = getattr(keyboard.Key, nombre, None) or keyboard.KeyCode.from_char(nombre[:1])

        def al_pulsar(tecla):
            if tecla == objetivo:
                self.detener()

        try:
            self._teclado = keyboard.Listener(on_press=al_pulsar)
            self._teclado.daemon = True
            self._teclado.start()
        except Exception:
            self._teclado = None

    def _autodetectar_lan(self):
        """Al abrir un mundo en LAN, Minecraft elige un puerto nuevo cada vez:
        lo buscamos solos para que no tengas que copiarlo."""
        cm = self.cfg["minecraft"]
        if str(cm.get("host", "localhost")).lower() not in ("localhost", "127.0.0.1", ""):
            return
        if self.puente and self.puente.vivo() and self.puente.estado().get("conectado"):
            return
        from .agente_minecraft import detectar_lan
        self.log("🔍 Buscando tu mundo abierto en LAN…")
        try:
            mundos = detectar_lan(3.5)
        except OSError:
            mundos = []
        if not mundos:
            self.log(f"   No veo ningún mundo en LAN; uso {cm.get('host')}:{cm.get('puerto')} "
                     "(si es un servidor, ignora este aviso).")
            return
        m = mundos[0]
        self.log(f"   Encontrado «{m['mundo']}» en el puerto {m['puerto']}.")
        if int(cm.get("puerto", 0)) != int(m["puerto"]) or cm.get("host") != m["host"]:
            cm["host"], cm["puerto"] = m["host"], int(m["puerto"])
            self.guardar_config()
            for f in list(self.oyentes_config):
                try:
                    f()
                except Exception:
                    pass

    def _crear_agente(self, trabajo: dict, llm: ClienteLLM):
        modo = trabajo["modo"]
        simular = bool(trabajo.get("simular"))
        comunes = dict(cfg=self.cfg, llm=llm, log=self.log, parar=self.parar, simular=simular)
        if modo == "escritorio":
            from .agente_escritorio import AgenteEscritorio
            return AgenteEscritorio(**comunes)
        if modo == "navegador":
            from .agente_navegador import AgenteNavegador
            return AgenteNavegador(**comunes, url_inicial=trabajo.get("url_inicial", ""))
        if self.cfg["minecraft"].get("submodo") == "pantalla":
            from .agente_escritorio import AgenteEscritorio
            return AgenteEscritorio(**comunes, minecraft=True)
        from .agente_minecraft import AgenteMinecraft
        return AgenteMinecraft(**comunes, puente=self.obtener_puente())

    def _correr(self, trabajo: dict):
        modo = trabajo["modo"]
        agente = None
        archivo_res = CARPETA_RESULTADOS / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{modo}.txt"
        hubo_resultados = False
        self._tecla_parar()
        tecla = str(self.cfg["general"].get("tecla_parar", "f12")).upper()
        try:
            if self.cfg["llm"].get("backend", "ollama") == "ollama":
                asegurar_ollama(self.cfg["llm"], self.log)
            if modo == "minecraft" and self.cfg["minecraft"].get("submodo") != "pantalla":
                self._autodetectar_lan()
            llm = self.cliente_llm()
            agente = self._crear_agente(trabajo, llm)
            agente.al_paso = self._progreso_paso
            self.log(f"══ {MODOS[modo]} · modelo {llm.modelo_para(agente.usa_vision)} · para detener: {tecla}"
                     + (" · SIMULACIÓN" if trabajo.get("simular") else ""), "titulo")
            agente.preparar()
            escuchar = modo == "minecraft" and trabajo.get("escuchar") and \
                self.cfg["minecraft"].get("submodo") != "pantalla"
            instruccion = str(trabajo.get("instruccion", "")).strip()
            max_pasos = trabajo.get("max_pasos") or None

            if escuchar:
                if instruccion:
                    self._una_vez(agente, instruccion, max_pasos, 1, 1, archivo_res)
                    hubo_resultados = True
                self._escuchar_chat(agente, max_pasos, archivo_res)
            else:
                total = int(trabajo.get("repeticiones") or 1)
                intervalo = float(trabajo.get("intervalo") or 0)
                i = 0
                while not self.parar.is_set() and (total <= 0 or i < total):
                    i += 1
                    self._una_vez(agente, instruccion.replace("{n}", str(i)), max_pasos, i, total, archivo_res)
                    hubo_resultados = True
                    if (total <= 0 or i < total) and intervalo > 0:
                        self.log(f"⏱ Esperando {intervalo:g} s hasta la siguiente repetición…")
                        if self.parar.wait(intervalo):
                            break
        except Detenido:
            self.log("■ Detenido por el usuario.", "aviso")
        except Exception as e:
            self._ultimo_exito = False
            self.ultimo_resultado = str(e)
            self.log(f"❌ {e}", "error")
            try:
                with open(CARPETA_REGISTROS / "errores.log", "a", encoding="utf-8") as f:
                    f.write(f"--- {datetime.now()}\n{traceback.format_exc()}\n")
            except OSError:
                pass
        finally:
            if agente is not None:
                try:
                    agente.cerrar()
                except Exception:
                    pass
            if self._teclado:
                try:
                    self._teclado.stop()
                except Exception:
                    pass
                self._teclado = None
            if hubo_resultados and archivo_res.exists():
                self.log(f"📄 Resultados guardados en: {archivo_res}")
            self.log("══ Fin", "titulo")
            fin = {"t": "fin_tarea", "modo": modo, "instruccion": str(trabajo.get("instruccion", ""))[:200],
                   "origen": str(trabajo.get("origen", "pc"))[:120],
                   "ok": self._ultimo_exito, "resumen": self.ultimo_resultado,
                   "detenido": self.parar.is_set(), "segundos": round(time.time() - trabajo.get("inicio", time.time())),
                   "archivo": archivo_res.name if hubo_resultados and archivo_res.exists() else None}
            self.trabajo = None
            self.progreso = {}
            self._avisar(False)
            self.emitir(fin)

    def _progreso_paso(self, datos: dict):
        """Cada paso del agente (mirando → pensando → actuando), para la barra de progreso de la interfaz."""
        # se conserva la última acción y el último pensamiento mientras la IA piensa el paso siguiente
        self.progreso = {**self.progreso, **datos, "ts": time.time()}
        self.emitir({"t": "paso", **self.progreso})

    def _una_vez(self, agente, instruccion, max_pasos, i, total, archivo_res, contexto="", titulo="Repetición"):
        etiqueta = f"{i}/{total if total > 0 else '∞'}" if titulo == "Repetición" else f"#{i}"
        self.progreso = {"repeticion": i, "total": total, "escuchando": titulo != "Repetición"}
        self.emitir({"t": "paso", **self.progreso})
        self.log(f"▶▶ {titulo} {etiqueta}: {instruccion[:120]}", "titulo")
        try:
            res = agente.ejecutar_tarea(instruccion, max_pasos=max_pasos, contexto=contexto)
        except TareaCancelada as e:
            self.log(f"■ Tarea cancelada: {e}", "aviso")
            return None
        self._ultimo_exito = bool(res.exito)
        icono = "✅" if res.exito else "⚠"
        self.log(f"{icono} {res.resumen or ('Hecho' if res.exito else 'No terminada')} "
                 f"({res.pasos} pasos, {res.segundos:.0f} s)", "resultado")
        self.ultimo_resultado = res.resumen
        with open(archivo_res, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%H:%M:%S}] {titulo} {etiqueta} · {'OK' if res.exito else 'SIN TERMINAR'}\n")
            f.write(f"  Instrucción: {instruccion}\n  Resultado: {res.resumen}\n")
            for n in res.notas:
                f.write(f"  - {n}\n")
            f.write("\n")
        return res

    def _escuchar_chat(self, agente, max_pasos, archivo_res):
        puente = agente.puente
        prefijo = self.cfg["minecraft"].get("prefijo") or self.cfg["minecraft"].get("usuario")
        puente.decir(f"¡Listo! Escribe en el chat: {prefijo} <orden>")
        self.log(f"👂 Escuchando el chat de Minecraft. Escribe en el juego: «{prefijo} trae 5 troncos»", "titulo")
        n = 0
        puente.mensajes()  # descarta órdenes antiguas
        while not self.parar.is_set():
            for m in puente.mensajes():
                if m.get("tipo") != "orden":
                    continue
                n += 1
                texto = m.get("texto", "")
                puente.decir(f"Vale: {texto[:80]}")
                res = self._una_vez(agente, texto, max_pasos, n, 0, archivo_res,
                                    contexto=f"Esta orden te la ha dado el jugador «{m.get('jugador')}» por el chat.",
                                    titulo=f"Orden de {m.get('jugador')}")
                if res is not None:
                    puente.decir(("Hecho: " if res.exito else "No pude: ") + (res.resumen or "")[:200])
                self.log("👂 Sigo escuchando el chat…")
            self.parar.wait(0.7)
