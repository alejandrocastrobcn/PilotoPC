// Leer un QR con la cámara del móvil.
//  · En la app Android: lector nativo (puente «PilotoApp.escanear(id)» → la app llama a window.__pilotoQR(id, texto)).
//  · En el navegador: BarcodeDetector (Chrome para Android) + cámara trasera. Necesita https (el túnel lo es).

interface Detector {
  detect(fuente: CanvasImageSource): Promise<{ rawValue: string }[]>;
}
declare global {
  interface Window {
    __pilotoQR?: (id: string, texto: string | null) => void;
    BarcodeDetector?: { new (o: { formats: string[] }): Detector; getSupportedFormats?: () => Promise<string[]> };
  }
}

export function hayEscanerNativo(): boolean {
  return typeof window.PilotoApp?.escanear === 'function';
}

export async function hayEscanerWeb(): Promise<boolean> {
  if (!window.isSecureContext || !window.BarcodeDetector || !navigator.mediaDevices?.getUserMedia) return false;
  try {
    const formatos = (await window.BarcodeDetector.getSupportedFormats?.()) ?? ['qr_code'];
    return formatos.includes('qr_code');
  } catch {
    return false;
  }
}

/** Abre el lector de la app Android. null si se cancela. */
export function escanearNativo(): Promise<string | null> {
  return new Promise((resolver) => {
    const id = 'qr' + Math.random().toString(36).slice(2, 10);
    const anterior = window.__pilotoQR;
    window.__pilotoQR = (i, texto) => {
      if (i !== id) return anterior?.(i, texto);
      window.__pilotoQR = anterior;
      resolver(texto || null);
    };
    (window.PilotoApp!.escanear as (id: string) => void)(id);
  });
}

/** Cámara en un <video> y lectura continua hasta encontrar un QR que `acepta` dé por bueno. */
export class EscanerWeb {
  private flujo: MediaStream | null = null;
  private vivo = false;
  private detector: Detector | null = null;

  constructor(private video: HTMLVideoElement) {}

  async iniciar(acepta: (texto: string) => boolean, alLeer: (texto: string) => void) {
    this.detector = new window.BarcodeDetector!({ formats: ['qr_code'] });
    this.flujo = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    });
    this.video.srcObject = this.flujo;
    this.video.muted = true;
    this.video.setAttribute('playsinline', '');
    await this.video.play();
    this.vivo = true;
    const vuelta = async () => {
      if (!this.vivo) return;
      try {
        if (this.video.readyState >= 2) {
          const codigos = await this.detector!.detect(this.video);
          const bueno = codigos.map((c) => c.rawValue).find(acepta);
          if (bueno && this.vivo) {
            this.detener();
            navigator.vibrate?.(30);
            alLeer(bueno);
            return;
          }
        }
      } catch {
        /* fotograma raro: seguir */
      }
      setTimeout(vuelta, 180);
    };
    vuelta();
  }

  detener() {
    this.vivo = false;
    this.flujo?.getTracks().forEach((t) => t.stop());
    this.flujo = null;
    this.video.srcObject = null;
  }
}

/** Lo que dice el QR del lanzador (solo para enseñarlo antes de confirmar; el PC lo vuelve a comprobar). */
export function leerQrLanzador(texto: string): { nombre: string } | null {
  const m = texto.match(/^pilotopc:\/\/lanzador#([A-Za-z0-9_-]+)$/);
  if (!m) return null;
  try {
    const b = m[1].replace(/-/g, '+').replace(/_/g, '/');
    const d = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(b + '='.repeat((4 - (b.length % 4)) % 4)), (c) => c.charCodeAt(0))));
    if (d?.v !== 2 || typeof d.t !== 'string' || typeof d.k !== 'string') return null;
    return { nombre: String(d.n || 'Navegador').slice(0, 60) };
  } catch {
    return null;
  }
}
