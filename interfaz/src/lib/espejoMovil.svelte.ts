// En la app Android: cómo va «compartir la pantalla con el PC» (lo cuenta la parte nativa al momento).
import { llamarNativo, nativo, type EstadoEspejo } from './android';

function leer(json: unknown): EstadoEspejo | null {
  if (typeof json !== 'string' || !json) return null;
  try {
    return JSON.parse(json) as EstadoEspejo;
  } catch {
    return null;
  }
}

class EspejoMovil {
  estado = $state<EstadoEspejo | null>(null);
  private enganchado = false;

  /** La app sabe compartir su pantalla (2.2 o más nueva). */
  get posible(): boolean {
    return typeof nativo()?.espejoEstado === 'function';
  }

  get activo(): boolean {
    const f = this.estado?.fase;
    return !!f && f !== 'fin';
  }

  enganchar() {
    if (!this.posible) return;
    if (!this.enganchado) {
      this.enganchado = true;
      window.__pilotoEspejo = (json: string) => {
        this.estado = leer(json);
      };
    }
    this.estado = leer(llamarNativo('espejoEstado'));
  }

  empezar() {
    llamarNativo('espejoEmpezar');
  }
  parar() {
    llamarNativo('espejoParar');
  }
  accesibilidad() {
    llamarNativo('espejoAccesibilidad');
  }
  infoApp() {
    llamarNativo('espejoInfoApp');
  }
}

export const espejoMovil = new EspejoMovil();
