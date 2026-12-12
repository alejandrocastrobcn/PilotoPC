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
import threading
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
    p.add_argument("--minimizado", action="store_true", help="arranca solo con el icono junto al reloj (al encender el PC)")
    p.add_argument("--ventana", choices=["webview", "navegador"], help=argparse.SUPPRESS)
    args = p.parse_args()

    sin_ventana = args.modo or args.tarea or args.comprobar or args.remoto or args.actualizar
    from piloto import espacio
    espacio.variables_de_usuario()   # modelos de IA y navegador en otro disco (MOVER_A_OTRO_DISCO.bat)
    from piloto import reparar
    if not reparar.revisar(con_ventana=not sin_ventana):
        lleno = espacio.poco_espacio()
        if lleno or espacio.disco_lleno(reparar.ultimo_error):
            _no_arranca("PilotoPC no puede instalar las piezas de la versión nueva.\n\n" + espacio.consejo_lleno(lleno))
        _no_arranca("Faltan librerías de PilotoPC y no se pudieron instalar (¿sin internet?).\n"
                    "Conéctate a internet y vuelve a abrir PilotoPC, o ejecuta INSTALAR.bat.")
    if not sin_ventana:
        try:
            from piloto.app import main as app_main
            sys.exit(app_main(minimizado=args.minimizado, ventana=args.ventana))
        except SystemExit:
            raise
        except Exception as e:  # con pythonw no hay consola: guardar y avisar
            _no_arranca(f"PilotoPC no pudo arrancar:\n{e}\n\n¿Has ejecutado INSTALAR.bat?")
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
        _solo_remoto(n)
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


def _no_arranca(mensaje: str):
    """Sin consola (pythonw) los errores no se ven: guardarlos y enseñarlos en un cuadro."""
    import traceback
    from pathlib import Path
    carpeta = Path(__file__).resolve().parent / "registros"
    try:   # con el disco lleno puede no poder escribirse: el cuadro de aviso sale igual
        carpeta.mkdir(exist_ok=True)
        with (carpeta / "errores.log").open("a", encoding="utf-8") as f:
            f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + mensaje + "\n" + traceback.format_exc() + "\n")
        mensaje += "\n\nDetalles en registros\\errores.log"
    except OSError:
        pass
    print(mensaje)
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, mensaje, "PilotoPC", 0x10 | 0x40000)
        except Exception:
            pass
    sys.exit(1)


def _solo_remoto(n):
    """PilotoPC sin ventana: solo el servidor, para usarlo desde el móvil u otro PC."""
    from piloto.servidor import Servidor
    from piloto.servidor.rutas import codigo_vinculacion
    if not n.cfg["remoto"].get("activo"):
        n.cfg["remoto"]["activo"] = True
        n.guardar_config()
    n.registro.suscribir(lambda e: print(e.get("texto", "")))
    s = Servidor(n)
    s.iniciar()
    threading.Thread(target=n.comprobar_modelo, daemon=True).start()
    print(f"PilotoPC {s.presentacion().get('version')} escuchando en el puerto {s.puerto}.")
    for url in s.urls_lan():
        print("  En la misma red:", url)
    if not s.dispositivos.hay_vinculados():
        v = codigo_vinculacion(s, "movil")
        print("\nEscanea este código con la app PilotoPC del móvil (caduca en 5 minutos):\n")
        try:
            import qrcode
            qr = qrcode.QRCode(border=1)
            qr.add_data(v["texto"])
            qr.print_ascii(invert=True)
        except Exception:
            print(v["texto"])
    print("\nCtrl+C para salir.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    n.detener()
    n.esperar_fin(8)
    s.detener()
    n.desconectar_bot()
    from piloto import motor
    motor.parar(print)


if __name__ == "__main__":
    main()
