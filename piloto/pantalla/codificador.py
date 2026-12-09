"""Convierte los fotogramas de la pantalla en vídeo comprimido para el móvil.

Orden de preferencia para H.264: la gráfica (NVIDIA → Intel → AMD) y, si no, el procesador (x264).
Si el móvil no sabe H.264: VP8. Si no tiene WebCodecs (navegador por http en la WiFi): imágenes JPEG.
Los fotogramas clave solo se mandan al empezar o cuando el móvil los pide (así se gasta poco).
"""
from __future__ import annotations

import io
import sys
import threading
from fractions import Fraction

import numpy as np

ES_WINDOWS = sys.platform.startswith("win")

# nivel → (ancho máximo, bits por segundo a 30 fps, calidad JPEG)
NIVELES = {
    "alta": (1920, 8_000_000, 82),
    "media": (1600, 3_500_000, 68),
    "baja": (1280, 1_500_000, 55),
    "minima": (960, 700_000, 45),
}
ORDEN_NIVELES = ["minima", "baja", "media", "alta"]

_HW_H264 = [
    ("h264_nvenc", "yuv420p", {"preset": "p1", "tune": "ull", "zerolatency": "1", "forced-idr": "1", "rc": "cbr",
                               "delay": "0", "profile": "main"}),
    ("h264_qsv", "nv12", {"preset": "veryfast", "look_ahead": "0", "async_depth": "1", "forced_idr": "1",
                          "profile": "main", "low_power": "0"}),
    ("h264_amf", "nv12", {"usage": "ultralowlatency", "quality": "speed", "rc": "cbr", "profile": "main",
                          "header_insertion_mode": "idr"}),
]
_X264 = ("libx264", "yuv420p", {"preset": "ultrafast", "tune": "zerolatency", "profile": "baseline",
                                "forced-idr": "1", "x264-params": "repeat-headers=1:scenecut=0:sliced-threads=1"})
_VP8 = ("libvpx", "yuv420p", {"deadline": "realtime", "cpu-used": "8", "lag-in-frames": "0",
                              "error-resilient": "1", "auto-alt-ref": "0", "static-thresh": "0"})

_cerrojo = threading.Lock()
_hw_bueno: list | None = None       # se averigua una vez: qué codificador de la gráfica funciona aquí


def tam_salida(ancho: int, alto: int, ancho_max: int) -> tuple[int, int]:
    """Tamaño de envío: no mayor que el monitor ni que el nivel, par y con la misma forma."""
    w = min(ancho, ancho_max)
    h = round(alto * w / ancho)
    return max(2, w - w % 2), max(2, h - h % 2)


def _abrir(nombre: str, fmt: str, opciones: dict, w: int, h: int, fps: int, bits: int):
    import av
    cc = av.CodecContext.create(nombre, "w")
    cc.width, cc.height = w, h
    cc.pix_fmt = fmt
    cc.time_base = Fraction(1, 1000)
    cc.framerate = Fraction(max(1, fps), 1)
    cc.bit_rate = bits
    cc.gop_size = 0x7FFFFFF            # fotogramas clave solo cuando se piden
    cc.max_b_frames = 0
    if nombre != "libx264":
        cc.options = dict(opciones)
    else:
        # x264: limitar picos (VBV) para que no se atasque una conexión lenta
        vbv = max(100, bits // 1000 // max(1, fps) * 3)
        cc.options = {**opciones, "x264-params": opciones["x264-params"] + f":vbv-maxrate={bits // 1000}:vbv-bufsize={vbv}"}
    cc.open()
    return cc


def _probar(nombre: str, fmt: str, opciones: dict) -> bool:
    import av
    try:
        cc = _abrir(nombre, fmt, opciones, 640, 360, 30, 1_000_000)
        f = av.VideoFrame.from_ndarray(np.zeros((360, 640, 3), np.uint8), format="bgr24").reformat(format=fmt)
        f.pts = 0
        f.pict_type = av.video.frame.PictureType.I
        paquetes = list(cc.encode(f)) + list(cc.encode(None))
        return any(bytes(p) for p in paquetes)
    except Exception:  # noqa: BLE001
        return False


def codificadores_h264() -> list:
    """Los codificadores H.264 que funcionan en este PC, del mejor al peor (se prueba una vez)."""
    global _hw_bueno
    with _cerrojo:
        if _hw_bueno is None:
            _hw_bueno = [c for c in _HW_H264 if ES_WINDOWS and _probar(*c)]
        return [*_hw_bueno, _X264]


def _codec_web(nombre: str, w: int, h: int) -> str:
    """El nombre que entiende WebCodecs (perfil y nivel H.264 según el tamaño)."""
    if nombre == "libvpx":
        return "vp8"
    nivel = "1F" if w * h <= 1280 * 720 else "2A" if w * h <= 1920 * 1088 else "33"
    perfil = "42E0" if nombre == "libx264" else "4D00"     # baseline restringido / main
    return f"avc1.{perfil}{nivel}"


class Codificador:
    """Codifica fotogramas BGRA. `tipo` = "h264" | "vp8" | "jpeg"."""

    def __init__(self, tipo: str, ancho_mon: int, alto_mon: int, nivel: str, fps: int):
        self.tipo = tipo
        self.nivel = nivel
        self.fps = fps
        ancho_max, bits, self.calidad_jpeg = NIVELES[nivel]
        self.bits = int(bits * min(1.5, max(0.4, fps / 30)))
        self.w, self.h = tam_salida(ancho_mon, alto_mon, ancho_max)
        self.cc = None
        self.nombre = "jpeg"
        self.codec = "jpeg"
        if tipo == "h264":
            ultimo = None
            for nombre, fmt, opciones in codificadores_h264():
                try:
                    self.cc = _abrir(nombre, fmt, opciones, self.w, self.h, fps, self.bits)
                    self.nombre, self.fmt = nombre, fmt
                    break
                except Exception as e:  # noqa: BLE001
                    ultimo = e
            if self.cc is None:
                raise RuntimeError(f"No hay codificador H.264: {ultimo}")
            self.codec = _codec_web(self.nombre, self.w, self.h)
        elif tipo == "vp8":
            nombre, self.fmt, opciones = _VP8
            self.cc = _abrir(nombre, self.fmt, opciones, self.w, self.h, fps, self.bits)
            self.nombre, self.codec = nombre, "vp8"

    @property
    def descripcion(self) -> str:
        motor = {"h264_nvenc": "gráfica NVIDIA", "h264_qsv": "gráfica Intel", "h264_amf": "gráfica AMD",
                 "libx264": "procesador", "libvpx": "procesador", "jpeg": "imágenes"}.get(self.nombre, self.nombre)
        return f"{'H.264' if self.tipo == 'h264' else self.tipo.upper()} · {motor}"

    def codificar(self, bgra: np.ndarray, clave: bool, pts_ms: int) -> list[tuple[bytes, bool]]:
        """Devuelve [(datos, es_clave)]. Para JPEG, cada imagen es «clave»."""
        import av
        if bgra.shape[2] == 4:
            frame = av.VideoFrame.from_ndarray(bgra, format="bgra")
        else:
            frame = av.VideoFrame.from_ndarray(bgra, format="bgr24")
        if self.tipo == "jpeg":
            from PIL import Image
            rgb = frame.reformat(width=self.w, height=self.h, format="rgb24", interpolation="BILINEAR").to_ndarray()
            buf = io.BytesIO()
            Image.fromarray(rgb).save(buf, "JPEG", quality=self.calidad_jpeg, optimize=False)
            return [(buf.getvalue(), True)]
        f = frame.reformat(width=self.w, height=self.h, format=self.fmt, interpolation="BILINEAR")
        f.pts = pts_ms
        if clave:
            f.pict_type = av.video.frame.PictureType.I
        return [(bytes(p), bool(p.is_keyframe)) for p in self.cc.encode(f)]

    def cerrar(self):
        self.cc = None
