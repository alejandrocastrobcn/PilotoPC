// Navegación por «#/sección» (funciona igual en el PC, por la WiFi, por el túnel y en la app Android).
function leer(): string {
  if (/^#(acceso|vincular)=/.test(location.hash)) return 'inicio';   // enlace del lanzador (lo lee api.ts)
  return decodeURIComponent(location.hash.replace(/^#\/?/, '')) || 'inicio';
}

class Rutas {
  actual = $state(leer());
  seccion = $derived(this.actual.split('/')[0]);
  sub = $derived(this.actual.split('/').slice(1).join('/'));

  constructor() {
    addEventListener('hashchange', () => {
      this.actual = leer();
      document.querySelector('main')?.scrollTo({ top: 0 });
    });
  }

  ir(ruta: string) {
    const nueva = '#/' + ruta.replace(/^#?\/?/, '');
    if (location.hash !== nueva) location.hash = nueva;
  }
}

export const rutas = new Rutas();
