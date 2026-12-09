#!/usr/bin/env python3
"""PilotoPC · una IA local que maneja tu PC.

Sin argumentos abre la ventana. Ejemplos de línea de comandos:
  python pilotopc.py --comprobar
  python pilotopc.py --modo navegador --instruccion "Busca el tiempo en Madrid y anótalo"
  python pilotopc.py --modo escritorio --instruccion "Abre la calculadora" --repetir 3 --intervalo 10
  python pilotopc.py --tarea "Ejemplo · Buscar el tiempo"
  python pilotopc.py --modo minecraft --escuchar          (el bot obedece al chat del juego)
  python pilotopc.py --remoto                              (solo control desde el móvil, sin ventana)
"""
from __future__ import annotations

import argparse
import signal
import sys
import time


def _consola_utf8():
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main():
    _consola_utf8()
    p = argparse.ArgumentParser(description="PilotoPC: IA local que maneja tu PC")
    p.add_argument("--modo", choices=["escritorio", "navegador", "minecraft"])
    p.add_argument("--instruccion", "-i", default="")
    p.add_argument("--tarea", "-t", help="nombre de una tarea guardada en tareas.json")
    p.add_argument("--repetir", "-r", type=int, default=None, help="repeticiones (0 = sin fin)")
    p.add_argument("--intervalo", type=float, default=None, help="segundos entre repeticiones")
    p.add_argument("--max-pasos", type=int, default=None)
    p.add_argument("--url", default="", help="página inicial (modo navegador)")
    p.add_argument("--simular", action="store_true", help="no ejecuta acciones, solo muestra lo que haría")
    p.add_argument("--escuchar", action="store_true", help="Minecraft: obedecer órdenes del chat del juego")
    p.add_argument("--comprobar", action="store_true", help="comprueba que todo funciona en este PC (🩺)")
    p.add_argument("--remoto", action="store_true", help="arranca solo el control remoto para el móvil")
    p.add_argument("--actualizar", action="store_true", help="busca e instala la última versión desde GitHub")
    p.add_argument("--minimizado", action="store_true", help="abre la ventana minimizada (al encender el PC)")
    args = p.parse_args()

    sin_ventana = args.modo or args.tarea or args.comprobar or args.remoto or args.actualizar
    if not sin_ventana:
        try:
            from piloto.gui import main as gui_main
            gui_main(minimizado=args.minimizado)
        except Exception as e:  # con pythonw no hay consola: guardar y avisar
            import traceback
            from pathlib import Path
            carpeta = Path(__file__).resolve().parent / "registros"
            carpeta.mkdir(exist_ok=True)
            (carpeta / "errores.log").open("a", encoding="utf-8").write(traceback.format_exc() + "\n")
            mensaje = (f"PilotoPC no pudo arrancar:\n{e}\n\n¿Has ejecutado INSTALAR.bat?\n"
                       f"Detalles en registros\\errores.log")
            print(mensaje)
            try:
                import tkinter
                from tkinter import messagebox
                tkinter.Tk().withdraw()
                messagebox.showerror("PilotoPC", mensaje)
            except Exception:
                pass
            sys.exit(1)
        return

    from piloto.control import activar_dpi
    from piloto.nucleo import Nucleo
    activar_dpi()
    n = Nucleo()

    if args.comprobar:
        from piloto.diagnostico import ERROR, comprobar_todo
        resultados = comprobar_todo(n.cfg, n, lambda texto, nivel="info": print(texto))
        sys.exit(1 if any(e == ERROR for _, e, _ in resultados) else 0)

    if args.actualizar:
        from piloto import VERSION
        from piloto.actualizar import ErrorActualizacion, descargar_e_instalar, hay_actualizacion, relanzar
        try:
            nueva = hay_actualizacion(n.cfg["actualizaciones"])
            if not nueva:
                print(f"Ya tienes la última versión ({VERSION}).")
                return
            print(f"Actualizando de {VERSION} a {nueva}…")
            relanzar(descargar_e_instalar(n.cfg["actualizaciones"], print), abrir_ventana=False)
            print("Listo. Las dependencias nuevas (si las hay) se instalan en segundo plano.")
        except ErrorActualizacion as e:
            print("ERROR:", e)
            sys.exit(1)
        return

    signal.signal(signal.SIGINT, lambda *a: n.detener())

    if args.remoto:
        from piloto.remoto import ServidorRemoto
        n.remoto = ServidorRemoto(n)
        n.remoto.iniciar()
        print(f"Abre en el móvil: {n.remoto.url()}  (PIN {n.cfg['remoto']['pin']}). Ctrl+C para salir.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            n.detener()
            n.remoto.detener()
            n.desconectar_bot()
        return

    cambios = {}
    if args.repetir is not None:
        cambios["repeticiones"] = args.repetir
    if args.intervalo is not None:
        cambios["intervalo"] = args.intervalo
    if args.max_pasos:
        cambios["max_pasos"] = args.max_pasos
    if args.simular:
        cambios["simular"] = True
    if args.tarea:
        error = n.ejecutar_tarea_guardada(args.tarea, **cambios)
    else:
        trabajo = {"modo": args.modo, "instruccion": args.instruccion, "url_inicial": args.url,
                   "escuchar": args.escuchar, "repeticiones": 1, "intervalo": 0, **cambios}
        error = n.ejecutar(trabajo)
    if error:
        print("ERROR:", error)
        sys.exit(2)
    try:
        while n.ocupado:
            time.sleep(0.3)
    except KeyboardInterrupt:
        n.detener()
        n.esperar_fin(10)
    n.desconectar_bot()


if __name__ == "__main__":
    main()
