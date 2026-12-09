"""Ventana principal de PilotoPC (customtkinter)."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from . import VERSION, tareas
from .config import CARPETA_RESULTADOS, RAIZ
from .llm import ErrorLLM, asegurar_ollama
from .nucleo import MODOS, Nucleo

COLORES_NIVEL = {
    "error": "#f87171", "aviso": "#fbbf24", "resultado": "#4ade80", "titulo": "#93c5fd",
    "pensamiento": "#c4b5fd", "bot": "#6ee7b7", "nota": "#fde68a", "accion": "#e5e7eb", "info": "#cbd5e1",
}
PESTANAS = {"🖥️ Escritorio": "escritorio", "🌐 Navegador": "navegador", "⛏️ Minecraft": "minecraft", "📱 Móvil": None}
EJEMPLOS = {
    "escritorio": "Ej.: Abre el Bloc de notas y escribe una lista de la compra con 5 cosas.",
    "navegador": "Ej.: Entra en YouTube, busca «música lo-fi» y pon el primer vídeo.",
    "minecraft": "Ej.: Consigue 10 troncos, craftea una mesa de trabajo y ven hasta mí.",
}
ARCHIVO_SESION = RAIZ / ".sesion.json"   # lo que tenías escrito, para recuperarlo tras actualizarse


class App(ctk.CTk):
    def __init__(self, nucleo: Nucleo | None = None, minimizado: bool = False):
        self.nucleo = nucleo or Nucleo()
        cfg = self.nucleo.cfg
        ctk.set_appearance_mode(cfg["general"].get("tema", "dark"))
        ctk.set_default_color_theme("blue")
        super().__init__()
        self.title(f"PilotoPC {VERSION} · IA local que maneja tu PC")
        self.geometry("1040x800")
        self.minsize(900, 660)
        self._minimizada_por_mi = False
        self._ultimo_modo = "navegador"
        self._auto_descarga = False
        self._buscando_act = False
        self._act_pendiente = False
        self._aviso_act = False
        self._sesion = self._leer_sesion()
        self._poner_icono()
        self._crear_widgets()
        self._restaurar_sesion()
        self.nucleo.registro.suscribir(lambda e: self.after(0, self._pintar_linea, e))
        self.nucleo.oyentes_estado.append(lambda ocupado: self.after(0, self._al_cambiar_estado, ocupado))
        self.nucleo.oyentes_config.append(lambda: self.after(0, self._refrescar_minecraft))
        self.nucleo.oyentes_config.append(lambda: self.after(0, self.comprobar_modelo))
        for e in self.nucleo.registro.desde(0):
            self._pintar_linea(e)
        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.after(300, self.comprobar_modelo)
        self.after(800, self._avisar_si_actualizado)
        self.after(4000, self._revisar_actualizaciones)
        self.after(1500, self._aplicar_inicio_windows)
        if cfg["remoto"].get("activo"):
            self.after(500, lambda: self._activar_remoto(True))
        self.log("👋 Bienvenido a PilotoPC. Todo se ejecuta en tu PC con tu propio modelo de IA (sin créditos).")
        if minimizado:
            self.iconify()

    def mostrar(self):
        """Trae la ventana al frente (p. ej. si la abres otra vez desde el icono)."""
        self._minimizada_por_mi = False
        self.deiconify()
        self.lift()
        try:
            self.attributes("-topmost", True)
            self.after(300, lambda: self.attributes("-topmost", False))
            self.focus_force()
        except tk.TclError:
            pass

    # ---------------------------------------------------------------- UI ----
    def _poner_icono(self):
        ico = RAIZ / "piloto" / "web" / "icono.ico"
        png = RAIZ / "piloto" / "web" / "icono.png"
        try:
            if sys.platform.startswith("win") and ico.exists():
                self.iconbitmap(str(ico))
            elif png.exists():
                self._icono_png = tk.PhotoImage(file=str(png))
                self.iconphoto(True, self._icono_png)
        except Exception:
            pass

    def _refrescar_minecraft(self):
        cm = self.nucleo.cfg["minecraft"]
        for ent, valor in ((self.ent_host, cm.get("host", "localhost")), (self.ent_puerto, cm.get("puerto", 25565))):
            ent.delete(0, "end")
            ent.insert(0, str(valor))

    def _crear_widgets(self):
        cfg = self.nucleo.cfg
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(5, weight=1)

        # Cabecera
        cab = ctk.CTkFrame(self, fg_color="transparent")
        cab.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 4))
        cab.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(cab, text="PilotoPC", font=ctk.CTkFont(size=24, weight="bold")).grid(row=0, column=0, sticky="w")
        self.lbl_modelo = ctk.CTkLabel(cab, text="● Comprobando el modelo…", text_color="#9ca3af")
        self.lbl_modelo.grid(row=0, column=1, sticky="e", padx=10)
        self.btn_descargar = ctk.CTkButton(cab, text="⬇ Descargar modelo", width=150, command=self.descargar_modelo)
        ctk.CTkButton(cab, text="↻", width=36, command=self.comprobar_modelo).grid(row=0, column=3, padx=(0, 6))
        ctk.CTkButton(cab, text="🩺 Comprobar todo", width=140, fg_color="#374151",
                      command=self.diagnosticar).grid(row=0, column=4, padx=(0, 6))
        ctk.CTkButton(cab, text="⚙ Ajustes", width=100, command=self.abrir_ajustes).grid(row=0, column=5)

        # Pestañas de modo
        self.tabs = ctk.CTkTabview(self, height=190, command=self._al_cambiar_pestana)
        self.tabs.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
        for nombre in PESTANAS:
            self.tabs.add(nombre)
        self._tab_escritorio(self.tabs.tab("🖥️ Escritorio"))
        self._tab_navegador(self.tabs.tab("🌐 Navegador"))
        self._tab_minecraft(self.tabs.tab("⛏️ Minecraft"))
        self._tab_movil(self.tabs.tab("📱 Móvil"))
        # Una sola llamada a set(): dos seguidas (<100 ms) dejan la pestaña en blanco en customtkinter
        pestana = self._sesion.get("pestana")
        self.tabs.set(pestana if pestana in PESTANAS else "🌐 Navegador")

        # Instrucción
        marco = ctk.CTkFrame(self, fg_color="transparent")
        marco.grid(row=2, column=0, sticky="ew", padx=16)
        marco.grid_columnconfigure(0, weight=1)
        self.lbl_instr = ctk.CTkLabel(marco, text="¿Qué quieres que haga?", font=ctk.CTkFont(size=14, weight="bold"))
        self.lbl_instr.grid(row=0, column=0, sticky="w")
        self.txt_instr = ctk.CTkTextbox(marco, height=90, wrap="word", font=ctk.CTkFont(size=14))
        self.txt_instr.grid(row=1, column=0, sticky="ew", pady=(2, 0))
        self.lbl_ejemplo = ctk.CTkLabel(marco, text=EJEMPLOS["navegador"] + "   ·   Usa {n} para el número de repetición.",
                                        text_color="#9ca3af", font=ctk.CTkFont(size=12))
        self.lbl_ejemplo.grid(row=2, column=0, sticky="w")

        # Parámetros + botones
        fila = ctk.CTkFrame(self, fg_color="transparent")
        fila.grid(row=3, column=0, sticky="ew", padx=16, pady=(6, 4))
        ctk.CTkLabel(fila, text="Repeticiones").pack(side="left")
        self.ent_reps = ctk.CTkEntry(fila, width=56)
        self.ent_reps.insert(0, "1")
        self.ent_reps.pack(side="left", padx=(4, 2))
        ctk.CTkLabel(fila, text="(0 = sin fin)", text_color="#9ca3af", font=ctk.CTkFont(size=11)).pack(side="left", padx=(0, 12))
        ctk.CTkLabel(fila, text="Cada").pack(side="left")
        self.ent_intervalo = ctk.CTkEntry(fila, width=60)
        self.ent_intervalo.insert(0, "0")
        self.ent_intervalo.pack(side="left", padx=4)
        ctk.CTkLabel(fila, text="seg.").pack(side="left", padx=(0, 12))
        ctk.CTkLabel(fila, text="Máx. pasos").pack(side="left")
        self.ent_pasos = ctk.CTkEntry(fila, width=50)
        self.ent_pasos.insert(0, "40")
        self.ent_pasos.pack(side="left", padx=(4, 12))
        self.chk_simular = ctk.CTkCheckBox(fila, text="Simular (no toca nada)")
        self.chk_simular.pack(side="left")
        self.btn_detener = ctk.CTkButton(fila, text="■ Detener", width=110, fg_color="#b91c1c", hover_color="#991b1b",
                                         state="disabled", command=self.nucleo.detener)
        self.btn_detener.pack(side="right")
        self.btn_ejecutar = ctk.CTkButton(fila, text="▶ Ejecutar", width=130, fg_color="#15803d", hover_color="#166534",
                                          font=ctk.CTkFont(size=14, weight="bold"), command=self.ejecutar)
        self.btn_ejecutar.pack(side="right", padx=8)

        # Tareas guardadas
        ft = ctk.CTkFrame(self, fg_color="transparent")
        ft.grid(row=4, column=0, sticky="ew", padx=16, pady=(2, 6))
        ctk.CTkLabel(ft, text="Tareas guardadas:").pack(side="left")
        self.opt_tareas = ctk.CTkOptionMenu(ft, width=330, values=self._nombres_tareas(), command=self.cargar_tarea)
        self.opt_tareas.pack(side="left", padx=6)
        self.opt_tareas.set("— elige una tarea —")
        ctk.CTkButton(ft, text="💾 Guardar", width=90, command=self.guardar_tarea).pack(side="left", padx=3)
        ctk.CTkButton(ft, text="🗑", width=36, fg_color="#374151", command=self.borrar_tarea).pack(side="left", padx=3)
        ctk.CTkButton(ft, text="📂 Resultados", width=110, fg_color="#374151",
                      command=lambda: _abrir_carpeta(CARPETA_RESULTADOS)).pack(side="right")
        ctk.CTkButton(ft, text="Limpiar registro", width=110, fg_color="#374151",
                      command=lambda: self.txt_log.delete("1.0", "end")).pack(side="right", padx=6)

        # Registro
        self.txt_log = ctk.CTkTextbox(self, wrap="word", font=ctk.CTkFont(family="Consolas", size=12))
        self.txt_log.grid(row=5, column=0, sticky="nsew", padx=16, pady=(0, 6))
        for nivel, color in COLORES_NIVEL.items():
            self.txt_log.tag_config(nivel, foreground=color)
        self.txt_log.tag_config("hora", foreground="#6b7280")
        tecla = cfg["general"].get("tecla_parar", "f12").upper()
        ctk.CTkLabel(self, text=f"Parada de emergencia: tecla {tecla} o lleva el ratón a la esquina superior izquierda.",
                     text_color="#9ca3af", font=ctk.CTkFont(size=11)).grid(row=6, column=0, sticky="w", padx=18, pady=(0, 8))

    def _tab_escritorio(self, t):
        ce = self.nucleo.cfg["escritorio"]
        self.chk_minimizar = ctk.CTkCheckBox(t, text="Minimizar esta ventana mientras trabaja (para que no estorbe en la pantalla)")
        self.chk_minimizar.grid(row=0, column=0, sticky="w", pady=4, columnspan=3)
        self.chk_juego = ctk.CTkCheckBox(t, text="Modo juego (teclas y ratón como un teclado real; para juegos)")
        self.chk_juego.grid(row=1, column=0, sticky="w", pady=4, columnspan=3)
        self.chk_capturas = ctk.CTkCheckBox(t, text="Guardar lo que ve la IA en registros/capturas (para revisar)")
        self.chk_capturas.grid(row=2, column=0, sticky="w", pady=4, columnspan=3)
        for chk, clave in ((self.chk_minimizar, "minimizar_ventana"), (self.chk_juego, "modo_juego"),
                           (self.chk_capturas, "guardar_capturas")):
            if ce.get(clave):
                chk.select()
        ctk.CTkLabel(t, text="Monitor:").grid(row=3, column=0, sticky="w")
        self.opt_monitor = ctk.CTkOptionMenu(t, width=80, values=["1", "2", "3"])
        self.opt_monitor.set(str(ce.get("monitor", 1)))
        self.opt_monitor.grid(row=3, column=1, sticky="w", padx=6)
        ctk.CTkLabel(t, text="La IA ve tu pantalla y usa ratón y teclado. Necesita un modelo con visión (p. ej. qwen3-vl).",
                     text_color="#9ca3af").grid(row=4, column=0, columnspan=4, sticky="w", pady=(6, 0))

    def _tab_navegador(self, t):
        cn = self.nucleo.cfg["navegador"]
        t.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(t, text="Página inicial (opcional):").grid(row=0, column=0, sticky="w")
        self.ent_url = ctk.CTkEntry(t, placeholder_text="https://…")
        self.ent_url.grid(row=0, column=1, columnspan=3, sticky="ew", padx=6, pady=4)
        if cn.get("url_inicial"):
            self.ent_url.insert(0, cn["url_inicial"])
        ctk.CTkLabel(t, text="Navegador:").grid(row=1, column=0, sticky="w")
        self.opt_canal = ctk.CTkOptionMenu(t, width=140, values=["chromium", "chrome", "msedge"])
        self.opt_canal.set(cn.get("canal", "chromium"))
        self.opt_canal.grid(row=1, column=1, sticky="w", padx=6, pady=4)
        self.chk_captura_web = ctk.CTkCheckBox(t, text="Enviar también captura al modelo (más preciso, más lento)")
        self.chk_captura_web.grid(row=2, column=0, columnspan=3, sticky="w", pady=3)
        self.chk_oculto = ctk.CTkCheckBox(t, text="Navegador oculto (trabaja en segundo plano)")
        self.chk_oculto.grid(row=3, column=0, columnspan=2, sticky="w", pady=3)
        self.chk_abierto = ctk.CTkCheckBox(t, text="Dejarlo abierto al terminar (hasta pulsar Detener)")
        self.chk_abierto.grid(row=3, column=2, columnspan=2, sticky="w", pady=3)
        for chk, clave in ((self.chk_captura_web, "usar_captura"), (self.chk_oculto, "oculto"),
                           (self.chk_abierto, "mantener_abierto")):
            if cn.get(clave):
                chk.select()
        ctk.CTkLabel(t, text="Usa su propio perfil: inicia sesión una vez en tus webs y se recordará.",
                     text_color="#9ca3af").grid(row=4, column=0, columnspan=4, sticky="w")

    def _tab_minecraft(self, t):
        cm = self.nucleo.cfg["minecraft"]
        self.seg_mc = ctk.CTkSegmentedButton(t, values=["Bot en mi mundo (recomendado)", "Controlar mi personaje (pantalla)"],
                                             command=lambda v: self._pintar_mc())
        self.seg_mc.set("Controlar mi personaje (pantalla)" if cm.get("submodo") == "pantalla" else "Bot en mi mundo (recomendado)")
        self.seg_mc.grid(row=0, column=0, columnspan=8, sticky="w", pady=(0, 6))
        self.mc_bot = ctk.CTkFrame(t, fg_color="transparent")
        self.mc_bot.grid(row=1, column=0, columnspan=8, sticky="ew")
        f = self.mc_bot
        ctk.CTkLabel(f, text="Servidor:").grid(row=0, column=0, sticky="w")
        self.ent_host = ctk.CTkEntry(f, width=140)
        self.ent_host.insert(0, cm.get("host", "localhost"))
        self.ent_host.grid(row=0, column=1, padx=4, pady=3)
        ctk.CTkLabel(f, text="Puerto:").grid(row=0, column=2)
        self.ent_puerto = ctk.CTkEntry(f, width=80)
        self.ent_puerto.insert(0, str(cm.get("puerto", 25565)))
        self.ent_puerto.grid(row=0, column=3, padx=4)
        ctk.CTkButton(f, text="🔍 Detectar mundo LAN", width=160, command=self.detectar_lan).grid(row=0, column=4, padx=6)
        ctk.CTkLabel(f, text="Versión:").grid(row=0, column=5)
        self.ent_version = ctk.CTkEntry(f, width=70)
        self.ent_version.insert(0, cm.get("version", "auto"))
        self.ent_version.grid(row=0, column=6, padx=4)
        ctk.CTkLabel(f, text="Nombre del bot:").grid(row=1, column=0, sticky="w")
        self.ent_usuario = ctk.CTkEntry(f, width=140)
        self.ent_usuario.insert(0, cm.get("usuario", "PilotoBot"))
        self.ent_usuario.grid(row=1, column=1, padx=4, pady=3)
        ctk.CTkLabel(f, text="Tu nombre:").grid(row=1, column=2)
        self.ent_dueno = ctk.CTkEntry(f, width=140, placeholder_text="tu nick en el juego")
        if cm.get("dueno"):
            self.ent_dueno.insert(0, cm["dueno"])
        self.ent_dueno.grid(row=1, column=3, columnspan=2, padx=4, sticky="w")
        ctk.CTkLabel(f, text="Cuenta:").grid(row=1, column=5)
        self.opt_auth = ctk.CTkOptionMenu(f, width=110, values=["offline", "microsoft"])
        self.opt_auth.set(cm.get("auth", "offline"))
        self.opt_auth.grid(row=1, column=6, padx=4)
        self.chk_escuchar = ctk.CTkCheckBox(f, text="Escuchar órdenes del chat del juego. Prefijo:")
        self.chk_escuchar.grid(row=2, column=0, columnspan=3, sticky="w", pady=3)
        if cm.get("escuchar_chat", True):
            self.chk_escuchar.select()
        self.ent_prefijo = ctk.CTkEntry(f, width=80)
        self.ent_prefijo.insert(0, cm.get("prefijo", "bot"))
        self.ent_prefijo.grid(row=2, column=3, sticky="w", padx=4)
        ctk.CTkButton(f, text="Desconectar bot", width=130, fg_color="#374151",
                      command=self.nucleo.desconectar_bot).grid(row=2, column=4, padx=6)
        self.mc_pantalla = ctk.CTkLabel(
            t, justify="left", text_color="#9ca3af",
            text="La IA mirará la pantalla y moverá TU personaje con teclado y ratón (experimental y más lento).\n"
                 "Pon Minecraft en modo ventana, entra en el mundo y pulsa Ejecutar: tendrás 3 segundos para volver al juego.")
        self._pintar_mc()

    def _pintar_mc(self):
        if self.seg_mc.get().startswith("Bot"):
            self.mc_pantalla.grid_forget()
            self.mc_bot.grid(row=1, column=0, columnspan=8, sticky="ew")
        else:
            self.mc_bot.grid_forget()
            self.mc_pantalla.grid(row=1, column=0, columnspan=8, sticky="w")

    def _tab_movil(self, t):
        cr = self.nucleo.cfg["remoto"]
        t.grid_columnconfigure(1, weight=1)
        self.lbl_qr = ctk.CTkLabel(t, text="", width=150, height=150)
        self.lbl_qr.grid(row=0, column=0, rowspan=4, padx=(0, 14))
        self.sw_remoto = ctk.CTkSwitch(t, text="Permitir controlar PilotoPC desde el móvil (misma WiFi)",
                                       command=lambda: self._activar_remoto(bool(self.sw_remoto.get())))
        self.sw_remoto.grid(row=0, column=1, sticky="w")
        self.lbl_url = ctk.CTkLabel(t, text="Desactivado", font=ctk.CTkFont(size=15, weight="bold"), justify="left")
        self.lbl_url.grid(row=1, column=1, sticky="w", pady=4)
        fila = ctk.CTkFrame(t, fg_color="transparent")
        fila.grid(row=2, column=1, sticky="w")
        self.chk_captura_movil = ctk.CTkCheckBox(fila, text="Dejar ver la pantalla del PC desde el móvil",
                                                 command=self._guardar_remoto)
        if cr.get("permitir_captura", True):
            self.chk_captura_movil.select()
        self.chk_captura_movil.pack(side="left")
        ctk.CTkButton(fila, text="Cambiar PIN", width=100, fg_color="#374151", command=self._nuevo_pin).pack(side="left", padx=10)
        ctk.CTkLabel(t, justify="left", text_color="#9ca3af", font=ctk.CTkFont(size=12),
                     text="Escanea el QR con la cámara del móvil (entra con el PIN ya puesto). Android: al final del panel\n"
                          "pulsa «Instalar la app» (encuentra el PC sola). iPhone: Compartir → «Añadir a pantalla de inicio».\n"
                          "Si Windows pregunta, permite el acceso en «Redes privadas». Fuera de casa: LEEME (Tailscale)."
                     ).grid(row=3, column=1, sticky="w", pady=(6, 0))
        self.chk_inicio = ctk.CTkCheckBox(t, text="Abrir PilotoPC al encender el PC (minimizado), así el móvil siempre conecta",
                                          command=self._cambiar_inicio_windows)
        if self.nucleo.cfg["general"].get("iniciar_con_windows", True):
            self.chk_inicio.select()
        self.chk_inicio.grid(row=4, column=1, sticky="w", pady=(8, 0))

    def _cambiar_inicio_windows(self):
        self.nucleo.cfg["general"]["iniciar_con_windows"] = bool(self.chk_inicio.get())
        self.nucleo.guardar_config()
        self._aplicar_inicio_windows(avisar=True)

    def _aplicar_inicio_windows(self, avisar: bool = False):
        from .sistema import inicio_con_windows
        activo = bool(self.nucleo.cfg["general"].get("iniciar_con_windows", True))
        error = inicio_con_windows(activo)
        if error:
            self.log(f"⚠ No pude cambiar el inicio con Windows: {error}", "aviso")
        elif avisar:
            self.log("✅ PilotoPC se abrirá solo al encender el PC." if activo
                     else "PilotoPC ya no se abrirá al encender el PC.")

    # --------------------------------------------------------- remoto ----
    def _activar_remoto(self, activo: bool):
        from .remoto import ServidorRemoto
        n = self.nucleo
        if activo:
            if n.remoto is None:
                n.remoto = ServidorRemoto(n)
            try:
                n.remoto.iniciar()
            except OSError as e:
                self.log(f"❌ No se pudo abrir el puerto {n.cfg['remoto'].get('puerto')}: {e}", "error")
                self.sw_remoto.deselect()
                return
            self.sw_remoto.select()
        elif n.remoto:
            n.remoto.detener()
        n.cfg["remoto"]["activo"] = activo
        n.guardar_config()
        self._pintar_remoto()

    def _pintar_remoto(self):
        n = self.nucleo
        if n.remoto and n.remoto.activo:
            url = n.remoto.url()
            self.lbl_url.configure(text=f"{url}\nPIN: {n.cfg['remoto']['pin']}")
            try:
                import qrcode
                img = qrcode.make(n.remoto.url(con_pin=True), border=2).get_image().convert("RGB")
                self._qr = ctk.CTkImage(light_image=img, dark_image=img, size=(150, 150))
                self.lbl_qr.configure(image=self._qr, text="")
            except Exception:
                self.lbl_qr.configure(text="(instala 'qrcode'\npara ver el QR)")
        else:
            self.lbl_url.configure(text="Desactivado")
            self.lbl_qr.configure(image=None, text="")

    def _nuevo_pin(self):
        from .remoto import ServidorRemoto
        n = self.nucleo
        if n.remoto is None:
            n.remoto = ServidorRemoto(n)
        pin = n.remoto.nuevo_pin()
        self.log(f"📱 Nuevo PIN: {pin}")
        self._pintar_remoto()

    def _guardar_remoto(self):
        self.nucleo.cfg["remoto"]["permitir_captura"] = bool(self.chk_captura_movil.get())
        self.nucleo.guardar_config()

    # ------------------------------------------------------- acciones ----
    def log(self, texto, nivel="info"):
        self.nucleo.log(texto, nivel)

    def _pintar_linea(self, e):
        abajo = self.txt_log.yview()[1] > 0.98
        self.txt_log.insert("end", e["hora"] + "  ", "hora")
        self.txt_log.insert("end", e["texto"] + "\n", e["nivel"] if e["nivel"] in COLORES_NIVEL else "info")
        if int(self.txt_log.index("end-1c").split(".")[0]) > 4000:
            self.txt_log.delete("1.0", "500.0")
        if abajo:
            self.txt_log.see("end")

    def _modo_actual(self) -> str:
        return PESTANAS.get(self.tabs.get()) or self._ultimo_modo

    def _al_cambiar_pestana(self):
        modo = PESTANAS.get(self.tabs.get())
        if modo:
            self._ultimo_modo = modo
            self.lbl_ejemplo.configure(text=EJEMPLOS[modo] + "   ·   Usa {n} para el número de repetición.")
        else:
            self.lbl_ejemplo.configure(text=f"(Se ejecutará en modo {MODOS[self._ultimo_modo]})")

    def _leer_formulario(self):
        cfg = self.nucleo.cfg
        ce, cn, cm = cfg["escritorio"], cfg["navegador"], cfg["minecraft"]
        ce["minimizar_ventana"] = bool(self.chk_minimizar.get())
        ce["modo_juego"] = bool(self.chk_juego.get())
        ce["guardar_capturas"] = bool(self.chk_capturas.get())
        ce["monitor"] = int(self.opt_monitor.get())
        cn["url_inicial"] = self.ent_url.get().strip()
        cn["canal"] = self.opt_canal.get()
        cn["usar_captura"] = bool(self.chk_captura_web.get())
        cn["oculto"] = bool(self.chk_oculto.get())
        cn["mantener_abierto"] = bool(self.chk_abierto.get())
        cm["submodo"] = "bot" if self.seg_mc.get().startswith("Bot") else "pantalla"
        cm["host"] = self.ent_host.get().strip() or "localhost"
        cm["puerto"] = _entero(self.ent_puerto.get(), 25565)
        cm["version"] = self.ent_version.get().strip() or "auto"
        cm["usuario"] = self.ent_usuario.get().strip() or "PilotoBot"
        cm["dueno"] = self.ent_dueno.get().strip()
        cm["auth"] = self.opt_auth.get()
        cm["escuchar_chat"] = bool(self.chk_escuchar.get())
        cm["prefijo"] = self.ent_prefijo.get().strip() or "bot"
        self.nucleo.guardar_config()

    def ejecutar(self):
        self._leer_formulario()
        modo = self._modo_actual()
        instr = self.txt_instr.get("1.0", "end").strip()
        cm = self.nucleo.cfg["minecraft"]
        escuchar = modo == "minecraft" and cm["submodo"] == "bot" and cm["escuchar_chat"]
        trabajo = {
            "modo": modo, "instruccion": instr,
            "repeticiones": _entero(self.ent_reps.get(), 1),
            "intervalo": _entero(self.ent_intervalo.get(), 0),
            "max_pasos": _entero(self.ent_pasos.get(), 40),
            "simular": bool(self.chk_simular.get()),
            "url_inicial": self.nucleo.cfg["navegador"]["url_inicial"] if modo == "navegador" else "",
            "escuchar": escuchar,
        }
        if not instr and not escuchar:
            messagebox.showinfo("PilotoPC", "Escribe qué quieres que haga.")
            return
        pantalla = modo == "escritorio" or (modo == "minecraft" and cm["submodo"] == "pantalla")
        if pantalla and self.nucleo.cfg["escritorio"].get("minimizar_ventana", True):
            self._minimizada_por_mi = True
            self.iconify()
            if modo == "minecraft":
                self.log("⏳ Tienes 3 segundos para poner Minecraft delante…")
                self.after(3000, lambda: self._lanzar(trabajo))
                return
        self._lanzar(trabajo)

    def _lanzar(self, trabajo):
        error = self.nucleo.ejecutar(trabajo)
        if error:
            self._restaurar()
            messagebox.showwarning("PilotoPC", error)

    def _al_cambiar_estado(self, ocupado: bool):
        self.btn_ejecutar.configure(state="disabled" if ocupado else "normal")
        self.btn_detener.configure(state="normal" if ocupado else "disabled")
        if not ocupado:
            self._restaurar()
            if self._act_pendiente:
                self._act_pendiente = False
                self.after(5000, lambda: self.buscar_actualizacion(automatica=True))

    def _restaurar(self):
        if self._minimizada_por_mi:
            self._minimizada_por_mi = False
            self.deiconify()
            self.lift()

    # --------------------------------------------------------- tareas ----
    def _nombres_tareas(self):
        return [t["nombre"] for t in self.nucleo.tareas] or ["(sin tareas)"]

    def cargar_tarea(self, nombre):
        t = tareas.buscar(self.nucleo.tareas, nombre)
        if not t:
            return
        self.txt_instr.delete("1.0", "end")
        self.txt_instr.insert("1.0", t.get("instruccion", ""))
        for ent, clave, defecto in ((self.ent_reps, "repeticiones", 1), (self.ent_intervalo, "intervalo", 0)):
            ent.delete(0, "end")
            ent.insert(0, str(t.get(clave, defecto)))
        if t.get("max_pasos"):
            self.ent_pasos.delete(0, "end")
            self.ent_pasos.insert(0, str(t["max_pasos"]))
        modo = t.get("modo", "navegador")
        for pest, m in PESTANAS.items():
            if m == modo:
                self.tabs.set(pest)
        self._al_cambiar_pestana()
        if modo == "navegador":
            self.ent_url.delete(0, "end")
            if t.get("url_inicial"):
                self.ent_url.insert(0, t["url_inicial"])

    def guardar_tarea(self):
        instr = self.txt_instr.get("1.0", "end").strip()
        if not instr:
            messagebox.showinfo("PilotoPC", "Escribe primero la instrucción.")
            return
        actual = self.opt_tareas.get()
        dialogo = ctk.CTkInputDialog(text="Nombre de la tarea:", title="Guardar tarea")
        nombre = (dialogo.get_input() or "").strip()
        if not nombre:
            return
        modo = self._modo_actual()
        tarea = {"nombre": nombre, "modo": modo, "instruccion": instr,
                 "repeticiones": _entero(self.ent_reps.get(), 1), "intervalo": _entero(self.ent_intervalo.get(), 0),
                 "max_pasos": _entero(self.ent_pasos.get(), 40),
                 "url_inicial": self.ent_url.get().strip() if modo == "navegador" else ""}
        self.nucleo.tareas = tareas.poner(self.nucleo.tareas, tarea)
        self.nucleo.guardar_tareas()
        self.opt_tareas.configure(values=self._nombres_tareas())
        self.opt_tareas.set(nombre)
        self.log(f"💾 Tarea guardada: {nombre}" + (" (sustituye a la anterior)" if nombre == actual else ""))

    def borrar_tarea(self):
        nombre = self.opt_tareas.get()
        if not tareas.buscar(self.nucleo.tareas, nombre):
            return
        if not messagebox.askyesno("PilotoPC", f"¿Borrar la tarea «{nombre}»?"):
            return
        self.nucleo.tareas = [t for t in self.nucleo.tareas if t["nombre"] != nombre]
        self.nucleo.guardar_tareas()
        self.opt_tareas.configure(values=self._nombres_tareas())
        self.opt_tareas.set("— elige una tarea —")

    # ---------------------------------------------------------- modelo ----
    def comprobar_modelo(self):
        self.lbl_modelo.configure(text="● Comprobando el modelo…", text_color="#9ca3af")

        def tarea():
            asegurar_ollama(self.nucleo.cfg["llm"], self.log)
            ok, msg = self.nucleo.cliente_llm().comprobar()
            self.after(0, self._pintar_modelo, ok, msg)

        threading.Thread(target=tarea, daemon=True).start()

    def _pintar_modelo(self, ok, msg):
        self.lbl_modelo.configure(text=("● " if ok else "● ") + msg, text_color="#4ade80" if ok else "#f87171")
        if not ok and msg.startswith("Falta descargar"):
            self.btn_descargar.grid(row=0, column=2, padx=6)
            if not self._auto_descarga:  # la primera vez lo descarga solo
                self._auto_descarga = True
                self.log("⬇ Falta el modelo de IA: lo descargo automáticamente (solo esta vez).", "aviso")
                self.descargar_modelo()
        else:
            self.btn_descargar.grid_forget()
        if not ok and "no responde" in msg:
            self.log("ℹ No encuentro Ollama. Vuelve a ejecutar INSTALAR.bat (lo instala solo) o descárgalo de "
                     "https://ollama.com/download y pulsa ↻.", "aviso")

    def descargar_modelo(self):
        llm_cfg = self.nucleo.cfg["llm"]
        modelos = [m for m in {llm_cfg.get("modelo"), llm_cfg.get("modelo_texto")} if m]
        self.btn_descargar.configure(state="disabled", text="Descargando…")

        def tarea():
            cliente = self.nucleo.cliente_llm()
            try:
                for m in modelos:
                    self.log(f"⬇ Descargando {m} (puede tardar varios minutos)…")
                    cliente.descargar_modelo(m)
                self.log("✅ Modelo descargado.", "resultado")
            except ErrorLLM as e:
                self.log(f"❌ {e}", "error")
            self.after(0, lambda: (self.btn_descargar.configure(state="normal", text="⬇ Descargar modelo"),
                                   self.comprobar_modelo()))

        threading.Thread(target=tarea, daemon=True).start()

    def detectar_lan(self):
        self.log("🔍 Buscando mundos abiertos en LAN (4 s)… Abre tu mundo: Esc → «Abrir en LAN».")

        def tarea():
            from .agente_minecraft import detectar_lan
            try:
                mundos = detectar_lan()
            except OSError as e:
                self.log(f"❌ No se pudo escuchar la red local: {e}", "error")
                return
            self.after(0, self._pintar_lan, mundos)

        threading.Thread(target=tarea, daemon=True).start()

    def _pintar_lan(self, mundos):
        if not mundos:
            self.log("No encontré ningún mundo LAN. ¿Está abierto con «Abrir en LAN»?", "aviso")
            return
        m = mundos[0]
        self.ent_host.delete(0, "end")
        self.ent_host.insert(0, m["host"])
        self.ent_puerto.delete(0, "end")
        self.ent_puerto.insert(0, str(m["puerto"]))
        self.log(f"✅ Mundo encontrado: «{m['mundo']}» en {m['host']}:{m['puerto']}", "resultado")

    # --------------------------------------------------- actualizaciones ----
    def _avisar_si_actualizado(self):
        from .actualizar import leer_marca
        info = leer_marca()
        if info:
            self.log(f"✅ PilotoPC se ha actualizado de la versión {info.get('anterior')} a la {info.get('version')}.",
                     "resultado")
            for n in info.get("notas") or []:
                self.log(f"   {n}")
            self.after(6000, lambda: self.diagnosticar(automatico=True))  # tras cada actualización, revisar todo

    def diagnosticar(self, automatico: bool = False):
        error = self.nucleo.diagnosticar()
        if error and not automatico:
            messagebox.showinfo("PilotoPC", error)

    def _revisar_actualizaciones(self):
        """Al abrir y luego cada X minutos: si hay versión nueva, se instala sola (nunca en mitad de una tarea)."""
        self.buscar_actualizacion(automatica=True)
        minutos = max(5, _entero(self.nucleo.cfg.get("actualizaciones", {}).get("cada_minutos", 30), 30))
        self.after(minutos * 60_000, self._revisar_actualizaciones)

    def buscar_actualizacion(self, automatica: bool = False):
        ca = dict(self.nucleo.cfg.get("actualizaciones", {}))
        if automatica and not ca.get("automaticas", True):
            return
        if self._buscando_act:
            if not automatica:
                messagebox.showinfo("PilotoPC", "Ya estoy buscando actualizaciones.")
            return
        if self.nucleo.ocupado:
            if automatica:
                self._act_pendiente = True
            else:
                messagebox.showinfo("PilotoPC", "Espera a que termine la tarea en marcha.")
            return
        self._buscando_act = True

        def tarea():
            from .actualizar import ErrorActualizacion, descargar_e_instalar, hay_actualizacion
            n = self.nucleo
            reiniciar = False
            try:
                nueva = hay_actualizacion(ca)
                if not nueva:
                    if not automatica:
                        self.log(f"✅ Ya tienes la última versión ({VERSION}).", "resultado")
                    return
                n.bloqueo = "PilotoPC se está actualizando; vuelve a intentarlo en unos segundos."
                if n.ocupado:  # justo empezó una tarea: mejor al terminar
                    n.bloqueo = None
                    self._act_pendiente = True
                    self.log(f"ℹ Hay una versión nueva ({nueva}); se instalará al terminar la tarea.")
                    return
                self.log(f"⬆ Nueva versión {nueva} disponible (tienes la {VERSION}). Actualizando…", "titulo")
                cambios = descargar_e_instalar(ca, self.log)
                reiniciar = True
                self.after(0, self._reiniciar_para_actualizar, cambios)
            except Exception as e:
                if not automatica or not self._aviso_act:  # sin internet: avisar una vez, no cada media hora
                    self._aviso_act = True
                    texto = f"Actualización: {e}" if isinstance(e, ErrorActualizacion) else f"No se pudo actualizar: {e}"
                    self.log(f"⚠ {texto}", "aviso")
            finally:
                if not reiniciar:
                    n.bloqueo = None
                self._buscando_act = False

        threading.Thread(target=tarea, daemon=True).start()

    def _reiniciar_para_actualizar(self, cambios):
        from .actualizar import relanzar
        self.log("🔄 Reiniciando PilotoPC para terminar la actualización…", "titulo")
        self._guardar_sesion()
        minimizada = self._esta_minimizada() and not self._minimizada_por_mi
        relanzar(cambios, argumentos=["--minimizado"] if minimizada else [])
        self.after(1200, self._cerrar_sin_preguntar)

    def _esta_minimizada(self) -> bool:
        try:
            return self.state() in ("iconic", "withdrawn") or not self.winfo_viewable()
        except tk.TclError:
            return False

    def _guardar_sesion(self):
        import json
        try:
            datos = {"pestana": self.tabs.get(), "ultimo_modo": self._ultimo_modo,
                     "instruccion": self.txt_instr.get("1.0", "end").rstrip("\n"),
                     "repeticiones": self.ent_reps.get(), "intervalo": self.ent_intervalo.get(),
                     "max_pasos": self.ent_pasos.get(), "simular": bool(self.chk_simular.get())}
            ARCHIVO_SESION.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    @staticmethod
    def _leer_sesion() -> dict:
        import json
        if not ARCHIVO_SESION.exists():
            return {}
        try:
            datos = json.loads(ARCHIVO_SESION.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            datos = {}
        try:
            ARCHIVO_SESION.unlink()
        except OSError:
            pass
        return datos if isinstance(datos, dict) else {}

    def _restaurar_sesion(self):
        d = self._sesion
        if not d:
            return
        try:
            if d.get("ultimo_modo") in MODOS:
                self._ultimo_modo = d["ultimo_modo"]
            self._al_cambiar_pestana()
            if d.get("instruccion"):
                self.txt_instr.insert("1.0", d["instruccion"])
            for ent, clave in ((self.ent_reps, "repeticiones"), (self.ent_intervalo, "intervalo"),
                               (self.ent_pasos, "max_pasos")):
                if str(d.get(clave, "")).strip():
                    ent.delete(0, "end")
                    ent.insert(0, str(d[clave]))
            if d.get("simular"):
                self.chk_simular.select()
        except Exception:
            pass

    def _cerrar_sin_preguntar(self):
        try:
            self._leer_formulario()
        except Exception:
            pass
        self.nucleo.desconectar_bot()
        if self.nucleo.remoto:
            self.nucleo.remoto.detener()
        self.destroy()

    # --------------------------------------------------------- ajustes ----
    def abrir_ajustes(self):
        VentanaAjustes(self)

    def _cerrar(self):
        if self.nucleo.ocupado:
            if not messagebox.askyesno("PilotoPC", "Hay una tarea en marcha. ¿Detenerla y salir?"):
                return
            self.nucleo.detener()
            self.nucleo.esperar_fin(8)
        try:
            self._leer_formulario()
        except Exception:
            pass
        self.nucleo.desconectar_bot()
        if self.nucleo.remoto:
            self.nucleo.remoto.detener()
        self.destroy()


class VentanaAjustes(ctk.CTkToplevel):
    def __init__(self, app: App):
        super().__init__(app)
        self.app = app
        self.title("Ajustes de PilotoPC")
        self.geometry("640x620")
        self.transient(app)
        self.after(100, self.grab_set)
        cfg = app.nucleo.cfg
        cont = ctk.CTkScrollableFrame(self)
        cont.pack(fill="both", expand=True, padx=12, pady=12)
        cont.grid_columnconfigure(1, weight=1)
        self.campos = {}
        fila = 0

        def titulo(texto):
            nonlocal fila
            ctk.CTkLabel(cont, text=texto, font=ctk.CTkFont(size=15, weight="bold")).grid(
                row=fila, column=0, columnspan=2, sticky="w", pady=(10, 4))
            fila += 1

        def campo(etiqueta, seccion, clave, tipo="texto", valores=None, ayuda=""):
            nonlocal fila
            ctk.CTkLabel(cont, text=etiqueta).grid(row=fila, column=0, sticky="w", padx=(0, 10), pady=3)
            valor = cfg[seccion].get(clave)
            if tipo == "opcion":
                w = ctk.CTkOptionMenu(cont, values=valores)
                w.set(str(valor))
            elif tipo == "combo":
                w = ctk.CTkComboBox(cont, values=valores or [str(valor)])
                w.set(str(valor or ""))
            elif tipo == "bool":
                w = ctk.CTkCheckBox(cont, text=ayuda)
                if valor:
                    w.select()
            else:
                w = ctk.CTkEntry(cont, show="•" if clave == "api_key" else "")
                w.insert(0, str(valor if valor is not None else ""))
            w.grid(row=fila, column=1, sticky="ew", pady=3)
            fila += 1
            if ayuda and tipo != "bool":
                ctk.CTkLabel(cont, text=ayuda, text_color="#9ca3af", font=ctk.CTkFont(size=11), justify="left").grid(
                    row=fila, column=1, sticky="w")
                fila += 1
            self.campos[(seccion, clave, tipo)] = w
            return w

        titulo("Modelo de IA (local)")
        campo("Servidor", "llm", "backend", "opcion", ["ollama", "openai"],
              ayuda="ollama = recomendado. openai = LM Studio, llama.cpp, vLLM, Jan…")
        campo("Dirección", "llm", "url", ayuda="Ollama: http://localhost:11434 · LM Studio: http://localhost:1234")
        self.cb_modelo = campo("Modelo (con visión)", "llm", "modelo", "combo",
                               ayuda="Recomendado: qwen3-vl:8b (8-12 GB de VRAM) · qwen3-vl:4b (6-8 GB) · qwen3-vl:30b (24 GB)")
        self.cb_texto = campo("Modelo solo texto (opcional)", "llm", "modelo_texto", "combo",
                              ayuda="Más rápido para Navegador/Minecraft, ej. qwen3:8b. Vacío = usar el de arriba.")
        campo("Temperatura", "llm", "temperatura", ayuda="0-1. Más baja = más predecible.")
        campo("Contexto (tokens)", "llm", "contexto")
        campo("Tiempo máx. por respuesta (s)", "llm", "tiempo_max")
        campo("Coordenadas", "llm", "coordenadas", "opcion", ["auto", "norm1000", "pixel"],
              ayuda="auto: Qwen3-VL usa 0-1000, Qwen2.5-VL usa píxeles.")
        campo("Pensar antes de actuar", "llm", "pensar", "bool", ayuda="Solo modelos 'thinking' (más lento)")
        campo("Clave API", "llm", "api_key", ayuda="Normalmente vacía para modelos locales.")
        titulo("Escritorio")
        campo("Ancho de la captura (px)", "escritorio", "ancho_captura", ayuda="1280 va bien. Menos = más rápido.")
        campo("Espera tras cada acción (s)", "escritorio", "retardo")
        campo("Cuadrícula", "escritorio", "cuadricula", "bool", ayuda="Dibuja una cuadrícula con coordenadas")
        titulo("General")
        campo("Tecla de parada", "general", "tecla_parar", ayuda="f12, f10, pause… (funciona aunque la ventana esté minimizada)")
        campo("Tema", "general", "tema", "opcion", ["dark", "light", "system"])
        campo("Abrir al encender el PC", "general", "iniciar_con_windows", "bool",
              ayuda="Se abre minimizado. Útil para usarlo desde el móvil cuando quieras.")
        campo("Puerto del control remoto", "remoto", "puerto")
        titulo("Actualizaciones")
        campo("Repositorio de GitHub", "actualizaciones", "repo",
              ayuda="usuario/repositorio (vacío = alejandrocastrobcn/PilotoPC)")
        campo("Rama", "actualizaciones", "rama")
        campo("Automáticas", "actualizaciones", "automaticas", "bool",
              ayuda="Instalar solas las versiones nuevas (nunca en mitad de una tarea)")
        campo("Revisar cada (min)", "actualizaciones", "cada_minutos", ayuda="Mientras PilotoPC está abierto")

        botones = ctk.CTkFrame(self, fg_color="transparent")
        botones.pack(fill="x", padx=12, pady=(0, 12))
        ctk.CTkButton(botones, text="Guardar", command=self.guardar).pack(side="right")
        ctk.CTkButton(botones, text="Cancelar", fg_color="#374151", command=self.destroy).pack(side="right", padx=8)
        ctk.CTkButton(botones, text="Ver modelos instalados", fg_color="#374151",
                      command=self.cargar_modelos).pack(side="left")
        ctk.CTkButton(botones, text="Buscar actualizaciones", fg_color="#374151",
                      command=self._buscar_ahora).pack(side="left", padx=8)
        # Solo se guardan los campos que toques: si PilotoPC cambia algo solo mientras esta ventana
        # está abierta (p. ej. el modelo), no se pisa con el valor viejo.
        self._iniciales = {k: w.get() for k, w in self.campos.items()}
        self.cargar_modelos()

    def _buscar_ahora(self):
        self.guardar()
        self.app.buscar_actualizacion(automatica=False)

    def cargar_modelos(self):
        def tarea():
            try:
                modelos = self.app.nucleo.cliente_llm().listar_modelos()
            except ErrorLLM:
                modelos = []
            sugeridos = ["qwen3-vl:8b", "qwen3-vl:4b", "qwen3-vl:30b", "qwen2.5vl:7b", "gemma3:12b"]
            vals = modelos + [m for m in sugeridos if m not in modelos]
            self.after(0, lambda: (self.cb_modelo.configure(values=vals),
                                   self.cb_texto.configure(values=[""] + modelos + ["qwen3:8b"])))

        threading.Thread(target=tarea, daemon=True).start()

    def guardar(self):
        cfg = self.app.nucleo.cfg
        for (seccion, clave, tipo), w in self.campos.items():
            if w.get() == self._iniciales.get((seccion, clave, tipo)):
                continue
            if tipo == "bool":
                v = bool(w.get())
            else:
                v = w.get().strip() if isinstance(w.get(), str) else w.get()
                actual = cfg[seccion].get(clave)
                if isinstance(actual, bool):
                    v = str(v).lower() in ("1", "true", "si", "sí")
                elif isinstance(actual, int):
                    v = _entero(v, actual)
                elif isinstance(actual, float):
                    try:
                        v = float(str(v).replace(",", "."))
                    except ValueError:
                        v = actual
            cfg[seccion][clave] = v
        self.app.nucleo.guardar_config()
        self.app._aplicar_inicio_windows()
        if cfg["general"].get("iniciar_con_windows", True):
            self.app.chk_inicio.select()
        else:
            self.app.chk_inicio.deselect()
        ctk.set_appearance_mode(cfg["general"].get("tema", "dark"))
        self.app.log("⚙ Ajustes guardados.")
        self.app.comprobar_modelo()
        self.destroy()


def _entero(v, defecto):
    try:
        return int(float(str(v).replace(",", ".")))
    except (TypeError, ValueError):
        return defecto


def _abrir_carpeta(ruta):
    ruta.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("win"):
        os.startfile(str(ruta))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(ruta)])
    else:
        subprocess.Popen(["xdg-open", str(ruta)])


def main(minimizado: bool = False):
    from .control import activar_dpi
    from .sistema import InstanciaUnica
    instancia = InstanciaUnica()
    if not instancia.adquirir() and InstanciaUnica.avisar_a_la_abierta():
        return  # ya estaba abierto: lo hemos traído al frente
    activar_dpi()
    if sys.platform.startswith("win"):
        try:  # icono propio en la barra de tareas (y no el de Python)
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PilotoPC.App")
        except Exception:
            pass
    app = App(minimizado=minimizado)
    instancia.al_avisar = lambda: app.after(0, app.mostrar)
    try:
        app.mainloop()
    finally:
        instancia.liberar()
