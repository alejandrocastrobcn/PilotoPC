"""Sonido del PC en el móvil: captura lo que suena (WASAPI loopback) y lo manda en Opus.

Una sola captura compartida. Cada oyente elige formato: «opus» (con WebCodecs: ~96 kbit/s) o «pcm»
(sin WebCodecs: 24 kHz mono, ~384 kbit/s, para el navegador por http en la WiFi).
Cuando no suena nada, Windows no entrega datos y no se manda nada.
"""
from __future__ import annotations

import os
import sys
import threading
import time

import numpy as np

ES_WINDOWS = sys.platform.startswith("win")
TASA = 48000


class _FuenteWasapi:
    """Lo que suena por el altavoz predeterminado de Windows."""

    def __init__(self):
        import pyaudiowpatch as pyaudio
        self.pa = pyaudio.PyAudio()
        wasapi = self.pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        salida = self.pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
        if not salida.get("isLoopbackDevice"):
            for lb in self.pa.get_loopback_device_info_generator():
                if salida["name"] in lb["name"]:
                    salida = lb
                    break
            else:
                raise RuntimeError("No encuentro la salida de sonido para capturarla.")
        self.nombre = salida["name"]
        self.canales = max(1, int(salida["maxInputChannels"]))
        self.tasa = int(salida["defaultSampleRate"])
        self.bloque = self.tasa // 50                       # 20 ms
        self.stream = self.pa.open(format=pyaudio.paInt16, channels=self.canales, rate=self.tasa, input=True,
                                   input_device_index=salida["index"], frames_per_buffer=self.bloque)

    def leer(self) -> np.ndarray | None:
        """(muestras, canales) int16, o None si no suena nada ahora."""
        disponibles = self.stream.get_read_available()
        if disponibles <= 0:
            time.sleep(0.01)
            return None
        datos = self.stream.read(disponibles, exception_on_overflow=False)
        return np.frombuffer(datos, np.int16).reshape(-1, self.canales)

    def cerrar(self):
        try:
            self.stream.stop_stream()
            self.stream.close()
            self.pa.terminate()
        except Exception:  # noqa: BLE001
            pass


class _FuentePrueba:
    """Tono de prueba (solo para probar sin Windows: PILOTOPC_SONIDO_PRUEBA=1)."""
    nombre = "tono de prueba"
    canales, tasa = 2, TASA

    def __init__(self):
        self._t = 0
        self._siguiente = time.perf_counter()

    def leer(self):
        self._siguiente += 0.02
        espera = self._siguiente - time.perf_counter()
        if espera > 0:
            time.sleep(espera)
        n = TASA // 50
        t = (np.arange(n) + self._t) / TASA
        self._t += n
        s = (np.sin(2 * np.pi * 440 * t) * 6000).astype(np.int16)
        return np.stack([s, s], axis=1)

    def cerrar(self):
        pass


def _abrir_fuente():
    if os.environ.get("PILOTOPC_SONIDO_PRUEBA") == "1":
        return _FuentePrueba()
    if not ES_WINDOWS:
        raise RuntimeError("El sonido del PC solo se puede enviar desde Windows.")
    try:
        return _FuenteWasapi()
    except ImportError:
        raise RuntimeError("Falta PyAudioWPatch (vuelve a ejecutar INSTALAR.bat).") from None


class Sonido:
    """Captura compartida + codificación una vez por formato + reparto a los oyentes."""

    def __init__(self, log):
        self.log = log
        self._oyentes: dict[int, tuple[str, callable]] = {}
        self._cerrojo = threading.Lock()
        self._hilo: threading.Thread | None = None
        self._vivo = False
        self.error: str | None = None
        self.nombre = ""

    def suscribir(self, formato: str, enviar) -> int:
        """`enviar(bytes)` se llama desde el hilo de captura con cada paquete. Devuelve un id."""
        ident = id(enviar)
        with self._cerrojo:
            self._oyentes[ident] = ("pcm" if formato == "pcm" else "opus", enviar)
            hilo = self._hilo
            if hilo and hilo.is_alive() and self._vivo:
                return ident
        if hilo and hilo.is_alive():          # se estaba apagando: esperar a que acabe y volver a empezar
            hilo.join(2)
        with self._cerrojo:
            if not (self._hilo and self._hilo.is_alive()):
                self._vivo = True
                self.error = None
                self._hilo = threading.Thread(target=self._bucle, name="sonido", daemon=True)
                self._hilo.start()
        return ident

    def desuscribir(self, ident: int):
        with self._cerrojo:
            self._oyentes.pop(ident, None)
            if not self._oyentes:
                self._vivo = False

    def detener(self):
        with self._cerrojo:
            self._oyentes.clear()
            self._vivo = False

    def _bucle(self):
        import av
        fuente = None
        try:
            fuente = _abrir_fuente()
            self.nombre = fuente.nombre
            remuestreo = av.AudioResampler(format="s16", layout="stereo", rate=TASA)
            a_pcm = av.AudioResampler(format="s16", layout="mono", rate=24000)
            opus = av.CodecContext.create("libopus", "w")
            opus.sample_rate, opus.layout, opus.format, opus.bit_rate = TASA, "stereo", "s16", 96000
            opus.options = {"application": "lowdelay", "frame_duration": "20"}
            opus.open()
            fifo = av.AudioFifo()
            pts = 0
            disposicion = {1: "mono", 2: "stereo", 4: "quad", 6: "5.1", 8: "7.1"}.get(fuente.canales)
            while self._vivo:
                bloque = fuente.leer()
                if bloque is None or not len(bloque):
                    continue
                if disposicion is None:                       # canales raros: quedarse con los dos primeros
                    bloque = bloque[:, :2] if bloque.shape[1] >= 2 else np.repeat(bloque, 2, axis=1)
                    lay = "stereo"
                else:
                    lay = disposicion
                fr = av.AudioFrame.from_ndarray(np.ascontiguousarray(bloque).reshape(1, -1), format="s16", layout=lay)
                fr.sample_rate = fuente.tasa
                with self._cerrojo:
                    formatos = {f for f, _ in self._oyentes.values()}
                if "pcm" in formatos:
                    for m in a_pcm.resample(fr):
                        self._repartir("pcm", b"\x06" + m.to_ndarray().astype("<i2").tobytes())
                if "opus" in formatos:
                    for f48 in remuestreo.resample(fr):
                        fifo.write(f48)
                    while fifo.samples >= 960:
                        f = fifo.read(960)
                        f.pts = pts
                        pts += 960
                        for p in opus.encode(f):
                            self._repartir("opus", b"\x05" + bytes(p))
                else:
                    fifo = av.AudioFifo()
        except Exception as e:  # noqa: BLE001
            self.error = str(e)[:200]
            self.log(f"ℹ Sonido del PC: {self.error}")
            for _, enviar in list(self._oyentes.values()):
                try:
                    enviar(None)              # avisa a los oyentes de que no hay sonido
                except Exception:  # noqa: BLE001
                    pass
        finally:
            if fuente is not None:
                fuente.cerrar()

    def _repartir(self, formato: str, datos: bytes):
        with self._cerrojo:
            destinos = [e for f, e in self._oyentes.values() if f == formato]
        for enviar in destinos:
            try:
                enviar(datos)
            except Exception:  # noqa: BLE001
                pass
