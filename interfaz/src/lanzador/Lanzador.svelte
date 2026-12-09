<script lang="ts">
  // Lanzador: entrar en tu PC desde el navegador de otro ordenador, desde cualquier red.
  //  1) Enseña un QR con un tema y una clave de un solo uso.  2) Tu móvil (ya vinculado) lo escanea y el PC deja
  //  en ntfy, cifrado con esa clave, su dirección (túnel) y un código.  3) Aquí se canjea el código por una llave
  //  propia y se entra. Si «Recordar» está puesto, la próxima vez busca el PC solo (por su cita) y entra directo.
  import { onDestroy, onMount } from 'svelte';
  import { renderSVG } from 'uqr';
  import { ScanQrCode, Smartphone, LoaderCircle, PowerOff, RefreshCw, Trash2, Monitor, ShieldCheck, Lock } from '@lucide/svelte';
  import Logo from '../lib/Logo.svelte';
  import Boton from '../lib/ui/Boton.svelte';
  import Interruptor from '../lib/ui/Interruptor.svelte';
  import { aleatorio, b64, deB64, descifrar, escucharTema, leerTema } from './cripto';

  interface Cita { t: string; k: string; s: string }
  interface PcGuardado { pc: string; nombre: string; cita: Cita; token: string; guardado: number }
  interface Acceso { v: number; tipo: string; pc: string; nombre: string; url: string; codigo: string; cita: Cita; ts: number }
  interface Anuncio { v: number; pc: string; url: string | null; lan?: string[]; ts: number; motivo?: string }

  const CLAVE = 'pilotopc.lanzador';
  const SERVIDOR = (() => {
    const p = new URLSearchParams(location.search).get('ntfy');
    return p && /^(https:\/\/[A-Za-z0-9.-]+(:\d+)?|http:\/\/(127\.0\.0\.1|localhost)(:\d+)?)\/?$/.test(p) ? p.replace(/\/$/, '') : 'https://ntfy.sh';
  })();
  const ESTA_PAGINA = location.href.split('#')[0];

  type Fase = 'qr' | 'entrando' | 'buscando' | 'apagado' | 'error';
  let fase = $state<Fase>('qr');
  let recordar = $state(true);
  let qrSvg = $state('');
  let nombrePc = $state('');
  let texto = $state('');
  let error = $state<string | null>(null);
  let guardados = $state<PcGuardado[]>(leer());
  let actual = $state<PcGuardado | null>(null);
  let parar: (() => void) | null = null;
  let reintento: ReturnType<typeof setTimeout> | null = null;

  function leer(): PcGuardado[] {
    try {
      const d = JSON.parse(localStorage.getItem(CLAVE) || '{}');
      return Array.isArray(d.pcs) ? d.pcs.filter((p: PcGuardado) => p?.token && p?.cita?.t) : [];
    } catch {
      return [];
    }
  }
  function guardar(lista: PcGuardado[]) {
    guardados = lista;
    try {
      if (lista.length) localStorage.setItem(CLAVE, JSON.stringify({ pcs: lista }));
      else localStorage.removeItem(CLAVE);
    } catch {
      /* almacenamiento bloqueado */
    }
  }

  function nombreNavegador(): string {
    const ua = navigator.userAgent;
    const so = /Windows/.test(ua) ? 'Windows' : /Android/.test(ua) ? 'Android' : /Mac/.test(ua) ? 'Mac' : /Linux/.test(ua) ? 'Linux' : '';
    const nav = /Edg\//.test(ua) ? 'Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : 'Navegador';
    return so ? `${nav} en ${so}` : nav;
  }

  function limpiar() {
    parar?.();
    parar = null;
    if (reintento) clearTimeout(reintento);
    reintento = null;
  }

  // ------------------------------------------------------------- 1) QR nuevo ----
  function mostrarQr() {
    limpiar();
    fase = 'qr';
    error = null;
    const tema = 'pl_' + b64(aleatorio(16));          // 128 bits: imposible de adivinar
    const clave = aleatorio(32);
    // cuanto más corto, más fácil de leer: el servidor solo va si no es el normal
    const datos = { v: 2, t: tema, k: b64(clave), n: nombreNavegador(), ...(SERVIDOR !== 'https://ntfy.sh' ? { s: SERVIDOR } : {}) };
    const enlace = 'pilotopc://lanzador#' + b64(new TextEncoder().encode(JSON.stringify(datos)));
    qrSvg = renderSVG(enlace, { ecc: 'M', border: 1, blackColor: '#0a0c11', whiteColor: '#ffffff' });
    parar = escucharTema(SERVIDOR, tema, Math.floor(Date.now() / 1000) - 5, async (m) => {
      const a = await descifrar<Acceso>(clave, tema, m.message);
      if (a?.tipo === 'acceso' && a.url && a.codigo && fase === 'qr') entrarConCodigo(a);
    });
  }

  async function entrarConCodigo(a: Acceso) {
    limpiar();
    fase = 'entrando';
    nombrePc = a.nombre;
    texto = 'Conectando con tu PC…';
    const url = a.url.replace(/\/$/, '');
    let ultimo = '';
    for (let i = 0; i < 6; i++) {          // la dirección del túnel puede tardar unos segundos en existir
      try {
        const r = await fetch(url + '/api/vincular', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store',
          body: JSON.stringify({ codigo: a.codigo, nombre: nombreNavegador(), modelo: 'lanzador', recordar }),
        });
        const d = await r.json();
        if (!r.ok || !d.token) throw new Error(d.error || `Error ${r.status}`);
        if (recordar) {
          const resto = guardados.filter((p) => p.pc !== a.pc);
          guardar([{ pc: a.pc, nombre: a.nombre, cita: a.cita, token: d.token, guardado: Date.now() }, ...resto]);
        }
        irA(url, d.token, !recordar);
        return;
      } catch (e) {
        ultimo = (e as Error).message;
        if (/caducado|no válido/i.test(ultimo)) break;
        await new Promise((r) => setTimeout(r, 1500 * (i + 1)));
      }
    }
    fase = 'error';
    error = /fetch|network|load/i.test(ultimo) ? 'No llego a tu PC por Internet. Prueba otra vez en unos segundos.' : ultimo;
  }

  function irA(url: string, token: string, sesion: boolean) {
    texto = 'Entrando…';
    const frag = new URLSearchParams({ acceso: token, ...(sesion ? { sesion: '1' } : {}), lanzador: ESTA_PAGINA });
    location.replace(`${url}/#${frag.toString()}`);
  }

  // ------------------------------------------------------- 2) PC recordado ----
  async function buscar(p: PcGuardado) {
    limpiar();
    actual = p;
    nombrePc = p.nombre;
    fase = 'buscando';
    texto = 'Buscando tu PC…';
    error = null;
    const clave = deB64(p.cita.k);
    let anuncio: Anuncio | null = null;
    try {
      const ms = await leerTema(p.cita.s, p.cita.t);
      for (const m of ms) {
        const d = await descifrar<Anuncio>(clave, p.cita.t, m.message);
        if (d && d.pc === p.pc && (!anuncio || d.ts >= anuncio.ts)) anuncio = d;
      }
    } catch {
      fase = 'error';
      error = 'No pude consultar dónde está tu PC (¿sin Internet aquí?).';
      return;
    }
    // mientras tanto, si el PC se enciende o cambia de dirección, nos enteramos al momento
    parar = escucharTema(p.cita.s, p.cita.t, Math.floor(Date.now() / 1000), async (m) => {
      const d = await descifrar<Anuncio>(clave, p.cita.t, m.message);
      if (d && d.pc === p.pc && d.url && fase === 'apagado') probar(p, d);
    });
    if (!anuncio?.url) {
      fase = 'apagado';
      texto = anuncio?.motivo === 'apagado' ? 'El acceso desde el móvil está apagado en el PC.'
        : anuncio?.motivo === 'cerrado' ? 'PilotoPC está cerrado en tu PC.'
        : 'Tu PC parece apagado o sin Internet.';
      return;
    }
    probar(p, anuncio);
  }

  async function probar(p: PcGuardado, a: Anuncio) {
    const url = a.url!.replace(/\/$/, '');
    fase = 'buscando';
    texto = 'Conectando con tu PC…';
    try {
      const h = await (await fetch(url + '/api/hola', { cache: 'no-store' })).json();
      if (h.pc !== p.pc) throw new Error('otro');
      const r = await fetch(url + '/api/sesion', { headers: { Authorization: `Bearer ${p.token}` }, cache: 'no-store' });
      const d = await r.json().catch(() => ({}));
      if (r.ok || d.codigo === 'pin') {
        irA(url, p.token, false);
        return;
      }
      if (d.codigo === 'remoto_off') {
        fase = 'apagado';
        texto = 'El acceso desde el móvil está apagado en el PC.';
        return;
      }
      if (r.status === 401) {               // desvinculado desde el PC: olvidarlo y volver a vincular
        guardar(guardados.filter((x) => x.pc !== p.pc));
        mostrarQr();
        error = 'Este ordenador ya no está vinculado. Vuelve a escanear el código con tu móvil.';
        return;
      }
      throw new Error(d.error || `Error ${r.status}`);
    } catch {
      fase = 'apagado';
      texto = 'Tu PC no responde ahora mismo.';
      reintento = setTimeout(() => actual && buscar(actual), 20000);
    }
  }

  function olvidar(p: PcGuardado) {
    guardar(guardados.filter((x) => x.pc !== p.pc));
    actual = null;
    mostrarQr();
  }

  onMount(() => {
    if (location.hash === '#olvidar') {
      history.replaceState(null, '', ESTA_PAGINA);
      guardar([]);
    }
    if (guardados.length) buscar(guardados[0]);
    else mostrarQr();
  });
  onDestroy(limpiar);
</script>

<div class="lanzador">
  <div class="halo"></div>
  <main class="tarjeta">
    <div class="marca"><Logo tam={46} /><span>PilotoPC</span></div>

    {#if fase === 'qr'}
      <div class="titulo">
        <h1>Entra en tu PC desde aquí</h1>
        <p class="secundario">Desde cualquier red, sin instalar nada.</p>
      </div>
      <div class="cuerpo">
        <div class="qr" aria-label="Código QR para escanear con la app PilotoPC">
          {#if qrSvg}{@html qrSvg}{/if}
          <span class="esquina"><ScanQrCode size={18} /></span>
        </div>
        <ol class="pasos">
          <li><span class="n">1</span><span>Abre <strong>PilotoPC</strong> en tu móvil.</span></li>
          <li><span class="n">2</span><span>Ve a <strong>Dispositivos</strong> › <strong>Abrir en otro ordenador</strong>.</span></li>
          <li><span class="n">3</span><span>Apunta la cámara a este código.</span></li>
        </ol>
      </div>
      {#if error}<p class="error" role="alert">{error}</p>{/if}
      <div class="recordar">
        <div>
          <strong>Recordar este ordenador</strong>
          <span class="terciario diminuto">La próxima vez entrarás directo. Apágalo si el ordenador es compartido.</span>
        </div>
        <Interruptor activo={recordar} alCambiar={(v) => (recordar = v)} nombre="Recordar este ordenador" />
      </div>
      {#if guardados.length}
        <div class="otros">
          {#each guardados as p (p.pc)}
            <button class="pc" onclick={() => buscar(p)}><Monitor size={16} /> Entrar en «{p.nombre}»</button>
          {/each}
        </div>
      {/if}

    {:else if fase === 'entrando' || fase === 'buscando'}
      <div class="estado">
        <span class="anillo"><LoaderCircle size={30} class="gira" /></span>
        <h1>{nombrePc ? `«${nombrePc}»` : 'Tu PC'}</h1>
        <p class="secundario">{texto}</p>
      </div>
      {#if fase === 'buscando' && actual}
        <div class="acciones">
          <Boton variante="fantasma" tam="s" icono={Smartphone} onclick={mostrarQr}>Usar otro PC</Boton>
        </div>
      {/if}

    {:else if fase === 'apagado'}
      <div class="estado">
        <span class="anillo apagado"><PowerOff size={28} /></span>
        <h1>«{nombrePc}» no está disponible</h1>
        <p class="secundario">{texto}</p>
        <p class="espera terciario"><span class="latido"></span> Entraré solo en cuanto aparezca.</p>
      </div>
      <div class="acciones">
        <Boton icono={RefreshCw} onclick={() => actual && buscar(actual)}>Volver a probar</Boton>
        <Boton variante="fantasma" icono={Smartphone} onclick={mostrarQr}>Usar el móvil</Boton>
        {#if actual}<Boton variante="fantasma" icono={Trash2} onclick={() => actual && olvidar(actual)}>Olvidar</Boton>{/if}
      </div>

    {:else}
      <div class="estado">
        <span class="anillo apagado"><PowerOff size={28} /></span>
        <h1>No se pudo entrar</h1>
        <p class="secundario">{error}</p>
      </div>
      <div class="acciones">
        <Boton variante="primario" icono={RefreshCw} onclick={() => (actual ? buscar(actual) : mostrarQr())}>Volver a probar</Boton>
        {#if actual}<Boton variante="fantasma" icono={Smartphone} onclick={mostrarQr}>Usar el móvil</Boton>{/if}
      </div>
    {/if}

    <footer class="terciario diminuto">
      <span><Lock size={12} /> Cifrado de extremo a extremo</span>
      <span><ShieldCheck size={12} /> Tu PC pide su PIN</span>
    </footer>
  </main>
</div>

<style>
  :global(html), :global(body), :global(#app) { height: 100%; }
  .lanzador {
    position: relative; min-height: 100%; display: grid; place-items: center; overflow: auto;
    padding: max(24px, env(safe-area-inset-top)) 18px max(24px, env(safe-area-inset-bottom));
  }
  .halo {
    position: fixed; inset: 0; pointer-events: none;
    background: radial-gradient(700px 480px at 50% -5%, rgba(34, 211, 238, 0.14), transparent 70%),
      radial-gradient(560px 420px at 88% 105%, rgba(139, 92, 246, 0.12), transparent 70%);
  }
  .tarjeta {
    position: relative; width: min(760px, 100%); display: flex; flex-direction: column; gap: 26px; padding: 34px 34px 22px;
    border-radius: 30px; background: rgba(19, 22, 30, 0.84); border: 1px solid var(--borde-2);
    box-shadow: 0 40px 100px -40px rgba(0, 0, 0, 0.9); backdrop-filter: blur(22px); animation: aparecer var(--suave) both;
  }
  .marca { display: flex; align-items: center; gap: 12px; font-weight: 680; font-size: 19px; letter-spacing: -0.02em; }
  .titulo h1, .estado h1 { font-size: clamp(24px, 4vw, 32px); letter-spacing: -0.03em; line-height: 1.15; }
  .titulo p { margin-top: 6px; font-size: 15px; }
  .cuerpo { display: flex; gap: 34px; align-items: center; }
  .qr {
    position: relative; flex: none; width: 260px; height: 260px; padding: 16px; border-radius: 22px; background: #fff;
    box-shadow: 0 0 0 1px var(--borde-2), 0 0 70px -12px rgba(34, 211, 238, 0.45);
  }
  .qr :global(svg) { width: 100%; height: 100%; display: block; shape-rendering: crispEdges; }
  .esquina {
    position: absolute; right: -24px; bottom: -24px; display: grid; place-items: center; width: 40px; height: 40px; border-radius: 13px;  /* fuera del código: no tapa ni un cuadradito */
    background: var(--degradado); color: #071318; box-shadow: 0 8px 24px -6px rgba(34, 211, 238, 0.7);
  }
  .pasos { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 16px; font-size: 15.5px; line-height: 1.45; color: var(--texto-2); }
  .pasos li { display: flex; gap: 12px; align-items: flex-start; }
  .pasos strong { color: var(--texto); font-weight: 600; }
  .n {
    flex: none; display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%; font-size: 13px; font-weight: 650;
    background: var(--acento-suave); color: var(--acento);
  }
  .recordar {
    display: flex; align-items: center; justify-content: space-between; gap: 14px; padding: 13px 16px; border-radius: 16px;
    background: var(--superficie-2); border: 1px solid var(--borde);
  }
  .recordar div { display: flex; flex-direction: column; gap: 3px; }
  .recordar strong { font-size: 14px; font-weight: 560; }
  .otros { display: flex; flex-wrap: wrap; gap: 8px; margin-top: -10px; }
  .pc {
    display: inline-flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: 12px; border: 1px solid var(--borde-2);
    background: none; color: var(--texto-2); font-size: 13.5px;
  }
  .pc:hover { color: var(--texto); border-color: rgba(34, 211, 238, 0.4); }
  .estado { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 10px; padding: 18px 0 6px; }
  .estado p { font-size: 15px; max-width: 440px; }
  .anillo {
    display: grid; place-items: center; width: 72px; height: 72px; border-radius: 24px; margin-bottom: 6px;
    background: var(--acento-suave); color: var(--acento); box-shadow: 0 0 50px -10px rgba(34, 211, 238, 0.5);
  }
  .anillo.apagado { background: var(--superficie-3); color: var(--texto-3); box-shadow: none; }
  .anillo :global(.gira) { animation: girar 1s linear infinite; }
  @keyframes girar { to { transform: rotate(360deg); } }
  .espera { display: inline-flex; align-items: center; gap: 8px; font-size: 13px !important; }
  .latido { width: 8px; height: 8px; border-radius: 50%; background: var(--aviso); animation: latido 1.4s ease-in-out infinite; }
  .acciones { display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; }
  .error { color: var(--error); font-size: 14px; text-align: center; margin-top: -10px; }
  footer { display: flex; justify-content: center; gap: 18px; flex-wrap: wrap; padding-top: 14px; border-top: 1px solid var(--borde); }
  footer span { display: inline-flex; align-items: center; gap: 6px; }
  @media (max-width: 680px) {
    .tarjeta { padding: 26px 20px 18px; gap: 22px; }
    .cuerpo { flex-direction: column; gap: 26px; }
    .qr { width: min(260px, 78vw); height: min(260px, 78vw); }
  }
</style>
