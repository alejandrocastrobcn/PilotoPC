// Lo mismo que piloto/cita.py, en el navegador (WebCrypto): AES-256-GCM, tema como dato asociado,
// mensajes «p2.» + base64url(nonce de 12 bytes + cifrado + etiqueta).

export function b64(b: Uint8Array): string {
  let s = '';
  for (const x of b) s += String.fromCharCode(x);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export function deB64(t: string): Uint8Array {
  const s = t.replace(/-/g, '+').replace(/_/g, '/');
  return Uint8Array.from(atob(s + '='.repeat((4 - (s.length % 4)) % 4)), (c) => c.charCodeAt(0));
}

export function aleatorio(n: number): Uint8Array {
  return crypto.getRandomValues(new Uint8Array(n));
}

export async function descifrar<T = Record<string, unknown>>(clave: Uint8Array, tema: string, texto: string): Promise<T | null> {
  if (typeof texto !== 'string' || !texto.startsWith('p2.')) return null;
  try {
    const crudo = deB64(texto.slice(3));
    const k = await crypto.subtle.importKey('raw', clave as BufferSource, 'AES-GCM', false, ['decrypt']);
    const claro = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: crudo.slice(0, 12), additionalData: new TextEncoder().encode(tema) },
      k,
      crudo.slice(12),
    );
    const d = JSON.parse(new TextDecoder().decode(claro));
    return d && typeof d === 'object' ? (d as T) : null;
  } catch {
    return null;
  }
}

/** Mensajes guardados en un tema de ntfy (poll), del más viejo al más nuevo. */
export async function leerTema(servidor: string, tema: string, desde: string | number = 'all'): Promise<{ id: string; time: number; message: string }[]> {
  const r = await fetch(`${servidor}/${tema}/json?poll=1&since=${desde}`, { cache: 'no-store' });
  if (!r.ok) throw new Error(`ntfy ${r.status}`);
  return (await r.text())
    .split('\n')
    .map((l) => {
      try {
        return JSON.parse(l);
      } catch {
        return null;
      }
    })
    .filter((m) => m && (m.event ?? 'message') === 'message' && typeof m.message === 'string');
}

/** Escucha un tema (SSE) y, por si el SSE se corta (proxies), también pregunta cada 15 s. Devuelve «parar». */
export function escucharTema(servidor: string, tema: string, desde: number, alMensaje: (m: { id: string; message: string }) => void): () => void {
  const vistos = new Set<string>();
  const dar = (m: { id: string; message: string }) => {
    if (!m?.id || vistos.has(m.id)) return;
    vistos.add(m.id);
    alMensaje(m);
  };
  let es: EventSource | null = null;
  try {
    es = new EventSource(`${servidor}/${tema}/sse?since=${desde}`);
    es.onmessage = (e) => {
      try {
        const m = JSON.parse(e.data);
        if ((m.event ?? 'message') === 'message') dar(m);
      } catch {
        /* nada */
      }
    };
  } catch {
    es = null;
  }
  const t = setInterval(() => {
    leerTema(servidor, tema, desde).then((ms) => ms.forEach(dar)).catch(() => {});
  }, 15000);
  return () => {
    es?.close();
    clearInterval(t);
  };
}
