// Portapapeles de este dispositivo (lo del PC se pide a la API).
import { conexion } from './api';
import { imagenConLlave } from './archivos.svelte';

interface PuentePortapapeles { copiar?: (texto: string) => void }

/** Copia un texto aquí. Funciona también sin https (con el truco del cuadro de texto oculto). */
export async function copiarTexto(texto: string): Promise<boolean> {
  const p = window.PilotoApp as PuentePortapapeles | undefined;
  if (conexion.android && typeof p?.copiar === 'function') {
    p.copiar(texto);
    return true;
  }
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(texto);
      return true;
    }
  } catch { /* sigue abajo */ }
  const t = document.createElement('textarea');
  t.value = texto;
  t.setAttribute('readonly', '');
  t.style.cssText = 'position:fixed;top:-1000px;opacity:0';
  document.body.appendChild(t);
  t.select();
  let ok = false;
  try {
    ok = document.execCommand('copy');
  } catch { /* nada */ }
  t.remove();
  return ok;
}

/** Copia una imagen protegida del PC (portapapeles del PC) al de aquí. */
export async function copiarImagen(ruta: string): Promise<boolean> {
  try {
    if (!navigator.clipboard?.write || typeof ClipboardItem === 'undefined') return false;
    // Safari exige crear el ClipboardItem en el mismo gesto: le pasamos una promesa
    const blob = imagenConLlave(ruta).then((u) => fetch(u)).then((r) => r.blob())
      .then((b) => (b.type === 'image/png' ? b : new Blob([b], { type: 'image/png' })));
    await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
    return true;
  } catch {
    return false;
  }
}

export type LoQueHay = { texto: string } | { imagen: string } | null;

/** Lee el portapapeles de este dispositivo (pide permiso). Imagen → data URL en PNG. */
export async function leerDeAqui(): Promise<LoQueHay> {
  const p = window.PilotoApp as { leerPortapapeles?: () => string } | undefined;
  if (conexion.android && typeof p?.leerPortapapeles === 'function') {
    const t = p.leerPortapapeles();                // la WebView no deja leerlo: lo da Android
    return t ? { texto: t } : null;
  }
  if (!navigator.clipboard || !window.isSecureContext) throw new Error('Este navegador solo deja leer el portapapeles con conexión segura (https). Pega con Ctrl+V en el cuadro.');
  if (navigator.clipboard.read) {
    try {
      const items = await navigator.clipboard.read();
      for (const it of items) {
        const img = it.types.find((t) => t.startsWith('image/'));
        if (img) return { imagen: await aPng(await it.getType(img)) };
      }
      for (const it of items) {
        if (it.types.includes('text/plain')) return { texto: await (await it.getType('text/plain')).text() };
      }
    } catch { /* algunos navegadores solo tienen readText */ }
  }
  const t = await navigator.clipboard.readText();
  return t ? { texto: t } : null;
}

/** Convierte cualquier imagen (Blob/File) a data URL PNG (máx. 4096 px por lado). */
export async function aPng(b: Blob): Promise<string> {
  const bmp = await createImageBitmap(b);
  const k = Math.min(1, 4096 / Math.max(bmp.width, bmp.height));
  const c = document.createElement('canvas');
  c.width = Math.round(bmp.width * k);
  c.height = Math.round(bmp.height * k);
  c.getContext('2d')!.drawImage(bmp, 0, 0, c.width, c.height);
  bmp.close();
  return c.toDataURL('image/png');
}
