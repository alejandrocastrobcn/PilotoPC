<script lang="ts">
  // Lanzador de la app Android: lo primero que se ve al abrirla. Huella, vincular un PC (QR o código corto),
  // elegir entre varios PC y, mientras se busca el camino (WiFi o Internet), qué está pasando.
  // Toda la lógica vive en la parte nativa (Controlador.java); esto solo enseña su estado y le pasa los toques.
  import type { Component } from 'svelte';
  import {
    ArrowDownToLine, ChevronLeft, ChevronRight, Ellipsis, FingerprintPattern, Globe, Keyboard, LoaderCircle,
    Lock, Monitor, MonitorOff, Plus, Power, PowerOff, RefreshCw, ScanQrCode, ShieldAlert, Smartphone, Trash2,
    TriangleAlert, Unlink, Wifi, WifiOff,
  } from '@lucide/svelte';
  import Logo from '../lib/Logo.svelte';
  import Boton from '../lib/ui/Boton.svelte';
  import { escanearNativo } from '../lib/escaner';
  import { formatearCodigo, haceCuantoMs, leerEstado, llamar, puente, type Estado, type PcPublico } from './puente';

  const VACIO: Estado = { fase: 'vincular', paso: '', bloqueado: false, buscandoWifi: false, vinculando: '', pcs: [], encontrados: [] };
  const hayPuente = !!puente();
  let estado = $state<Estado>(leerEstado() ?? VACIO);
  let escaneando = $state(false);
  let elegido = $state<string | null>(null);
  let codigo = $state('');
  let menuPc = $state<PcPublico | null>(null);
  let confirmar = $state(false);
  const version = (() => {
    try {
      return String(puente()?.version?.() ?? '');
    } catch {
      return '';
    }
  })();

  window.__pilotoApp = (json: string) => {
    try {
      estado = JSON.parse(json) as Estado;
    } catch {
      /* mensaje raro: ignorar */
    }
  };

  /** Botón «atrás» de Android: true si lo resolvemos aquí (si no, la app se va al fondo). */
  window.__pilotoAtras = () => {
    if (menuPc) {
      cerrarMenu();
      return true;
    }
    const f = estado.fase;
    if (f === 'manual') {
      llamar('anadir');
      return true;
    }
    if ((f === 'vincular' || f === 'error' || f === 'buscando') && estado.pcs.length > (f === 'vincular' ? 0 : 1)) {
      llamar('verLista');
      return true;
    }
    return false;
  };

  const nombreActual = $derived(estado.actual?.nombre ?? 'tu PC');

  // Encender (Wake-on-LAN): reloj mientras el PC arranca
  const encendiendo = $derived(estado.fase === 'buscando' && estado.paso === 'encendiendo' && !!estado.encendiendoDesde);
  let ahora = $state(Date.now());
  $effect(() => {
    if (!encendiendo) return;
    ahora = Date.now();
    const t = setInterval(() => (ahora = Date.now()), 1000);
    return () => clearInterval(t);
  });
  const segundosEncendiendo = $derived(encendiendo ? Math.max(0, Math.floor((ahora - (estado.encendiendoDesde ?? ahora)) / 1000)) : 0);
  const avanceEncendiendo = $derived(encendiendo ? Math.min(1, (segundosEncendiendo * 1000) / (estado.encendiendoMs || 180000)) : 0);
  function reloj(s: number) {
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  }
  /** Errores en los que encender el PC puede ser la solución (no responde, no está…). */
  const ENCENDER_AYUDA = new Set(['no_responde', 'no_encontrado', 'sin_internet', 'otro', 'no_enciende']);
  const puedeEncender = $derived(!!estado.actual?.encender && ENCENDER_AYUDA.has(estado.error?.codigo ?? ''));
  const errorVincular = $derived(
    (estado.fase === 'vincular' || estado.fase === 'manual') && estado.error ? estado.error.texto : null,
  );
  const codigoListo = $derived(codigo.replace(/[^A-Z0-9]/g, '').length === 8);

  // en «manual», si solo hay un PC en la WiFi, queda elegido
  $effect(() => {
    const l = estado.encontrados;
    if (elegido && !l.some((e) => e.base === elegido)) elegido = null;
    if (!elegido && l.length === 1) elegido = l[0].base;
  });

  async function escanear() {
    if (escaneando) return;
    escaneando = true;
    try {
      const texto = await escanearNativo();
      if (texto) llamar('vincular', texto);
    } finally {
      escaneando = false;
    }
  }

  function vincularCodigo(e?: Event) {
    e?.preventDefault();
    if (elegido && codigoListo) llamar('vincularCodigo', elegido, codigo);
  }

  function abrirMenu(p: PcPublico) {
    confirmar = false;
    menuPc = p;
  }
  function cerrarMenu() {
    menuPc = null;
    confirmar = false;
  }
  function olvidar() {
    if (!menuPc) return;
    if (!confirmar) {
      confirmar = true;
      return;
    }
    llamar('olvidar', menuPc.pc);
    cerrarMenu();
  }

  interface InfoError { titulo: (n: string) => string; icono: Component; solo: boolean }
  const ERRORES: Record<string, InfoError> = {
    desvinculado: { titulo: () => 'Este móvil ya no está vinculado', icono: Unlink, solo: false },
    remoto_off: { titulo: (n) => `«${n}» no deja entrar desde el móvil`, icono: PowerOff, solo: true },
    internet_off: { titulo: () => 'Desde fuera de casa está apagado', icono: Globe, solo: true },
    cerrado: { titulo: (n) => `PilotoPC está cerrado en «${n}»`, icono: PowerOff, solo: true },
    sin_internet: { titulo: () => 'Sin conexión', icono: WifiOff, solo: true },
    no_encontrado: { titulo: (n) => `No encuentro «${n}»`, icono: MonitorOff, solo: true },
    no_responde: { titulo: (n) => `«${n}» no responde`, icono: MonitorOff, solo: true },
    bloqueado: { titulo: () => 'Demasiados intentos', icono: ShieldAlert, solo: false },
    encender_wifi: { titulo: () => 'Conéctate a la WiFi de casa', icono: WifiOff, solo: false },
    sin_encender: { titulo: (n) => `Aún no sé encender «${n}»`, icono: Power, solo: false },
    no_enciende: { titulo: (n) => `«${n}» no se ha encendido`, icono: PowerOff, solo: false },
    otro: { titulo: () => 'No se pudo entrar', icono: TriangleAlert, solo: true },
  };
  const infoError = $derived(ERRORES[estado.error?.codigo ?? 'otro'] ?? ERRORES.otro);
  const IconoError = $derived(infoError.icono);

  function rutaTexto(p: PcPublico): string {
    const r = p.ruta === 'internet' ? 'Por Internet' : p.ruta === 'wifi' ? 'En tu WiFi' : '';
    const h = haceCuantoMs(p.ultimoUso);
    return [r, h].filter(Boolean).join(' · ');
  }
</script>

<div class="app" data-fase={estado.fase}>
  <div class="halo" aria-hidden="true"></div>

  {#if !hayPuente}
    <main class="centro">
      <Logo tam={64} />
      <h1>PilotoPC</h1>
      <p class="secundario">Esta página es parte de la app de PilotoPC para Android.</p>
    </main>

  {:else if estado.fase === 'bloqueado'}
    <main class="centro">
      <div class="marca"><Logo tam={40} /><span>PilotoPC</span></div>
      <button class="huella" onclick={() => llamar('desbloquear')} aria-label="Desbloquear con la huella">
        <FingerprintPattern size={54} strokeWidth={1.4} />
      </button>
      <h1>Bloqueado</h1>
      <p class="secundario">Usa tu huella o el bloqueo de pantalla del móvil para entrar en tus PC.</p>
      <div class="pie">
        <Boton variante="primario" tam="l" ancho icono={FingerprintPattern} onclick={() => llamar('desbloquear')}>Desbloquear</Boton>
      </div>
    </main>

  {:else if estado.fase === 'vincular'}
    <header class="barra">
      {#if estado.pcs.length}
        <button class="atras" onclick={() => llamar('verLista')}><ChevronLeft size={20} /> Tus PC</button>
      {:else}
        <div class="marca"><Logo tam={30} /><span>PilotoPC</span></div>
      {/if}
    </header>
    <main class="pantalla">
      <div class="dibujo" aria-hidden="true">
        <span class="baldosa"><Smartphone size={30} strokeWidth={1.7} /></span>
        <span class="enlace"><span class="chispa"></span></span>
        <span class="baldosa grande"><Monitor size={38} strokeWidth={1.6} /></span>
      </div>
      <div class="titulo">
        <h1>{estado.pcs.length ? 'Añade otro PC' : 'Conecta con tu PC'}</h1>
        <p class="secundario">Controla tu PC desde aquí, en casa o desde cualquier red.</p>
      </div>
      <ol class="pasos">
        <li><span class="n">1</span><span>En el PC, abre <strong>PilotoPC</strong> y ve a <strong>Dispositivos</strong>.</span></li>
        <li><span class="n">2</span><span>Pulsa <strong>Vincular un móvil</strong>.</span></li>
        <li><span class="n">3</span><span>Escanea el código que aparece.</span></li>
      </ol>
      {#if errorVincular}<p class="aviso-error" role="alert"><TriangleAlert size={16} /> {errorVincular}</p>{/if}
      <div class="pie">
        <Boton variante="primario" tam="l" ancho icono={ScanQrCode} cargando={escaneando} onclick={escanear}>Escanear el código</Boton>
        <button class="enlace-texto" onclick={() => llamar('buscarEnWifi')}><Keyboard size={16} /> ¿Sin cámara? Usa el código de 8 letras</button>
      </div>
      {#if estado.actualizacion}{@render actualizar()}{/if}
    </main>

  {:else if estado.fase === 'manual'}
    <header class="barra">
      <button class="atras" onclick={() => llamar('anadir')}><ChevronLeft size={20} /> Volver</button>
    </header>
    <main class="pantalla">
      <div class="titulo">
        <h1>Vincular con el código</h1>
        <p class="secundario">El móvil tiene que estar en la misma WiFi que el PC.</p>
      </div>
      <section class="bloque">
        <div class="bloque-cab">
          <span>PC en esta WiFi</span>
          {#if estado.buscandoWifi}
            <span class="buscando-wifi"><LoaderCircle size={14} class="gira" /> Buscando…</span>
          {:else}
            <button class="enlace-texto pequeno" onclick={() => llamar('buscarEnWifi')}><RefreshCw size={14} /> Buscar otra vez</button>
          {/if}
        </div>
        {#if estado.encontrados.length}
          <div class="lista" role="radiogroup" aria-label="PC encontrados">
            {#each estado.encontrados as e (e.base)}
              <button class="fila" class:elegida={elegido === e.base} role="radio" aria-checked={elegido === e.base}
                onclick={() => (elegido = e.base)}>
                <span class="mini"><Monitor size={18} /></span>
                <span class="textos"><strong>{e.nombre}</strong><span class="terciario">{e.base.replace(/^https?:\/\//, '')}</span></span>
                <span class="marca-radio"></span>
              </button>
            {/each}
          </div>
        {:else if !estado.buscandoWifi}
          <div class="nada">
            <WifiOff size={22} />
            <p>No encuentro ningún PilotoPC en esta WiFi. Comprueba que el PC está encendido, con PilotoPC abierto y en la misma red.</p>
          </div>
        {/if}
      </section>
      <form class="bloque" onsubmit={vincularCodigo}>
        <label class="bloque-cab" for="codigo"><span>Código que enseña el PC</span></label>
        <input id="codigo" class="codigo" value={codigo} placeholder="ABCD-EFGH" autocomplete="off" autocapitalize="characters"
          spellcheck="false" inputmode="text" maxlength="9" disabled={!elegido}
          oninput={(e) => { codigo = formatearCodigo(e.currentTarget.value); e.currentTarget.value = codigo; }} />
        <span class="terciario diminuto">En el PC: Dispositivos › Vincular un móvil › «Sin cámara».</span>
      </form>
      {#if errorVincular}<p class="aviso-error" role="alert"><TriangleAlert size={16} /> {errorVincular}</p>{/if}
      <div class="pie">
        <Boton variante="primario" tam="l" ancho deshabilitado={!elegido || !codigoListo} onclick={() => vincularCodigo()}>Vincular</Boton>
      </div>
    </main>

  {:else if estado.fase === 'vinculando'}
    <main class="centro" aria-live="polite">
      <span class="anillo"><LoaderCircle size={34} class="gira" /></span>
      <h1>Vinculando</h1>
      <p class="secundario">Con «{estado.vinculando || 'tu PC'}». Un momento…</p>
    </main>

  {:else if estado.fase === 'lista'}
    <header class="barra">
      <div class="marca"><Logo tam={30} /><span>PilotoPC</span></div>
    </header>
    <main class="pantalla">
      <div class="titulo"><h1>Tus PC</h1></div>
      <div class="pcs">
        {#each estado.pcs as p (p.pc)}
          <div class="pc">
            <button class="pc-entrar" onclick={() => llamar('conectar', p.pc)}>
              <span class="baldosa pequena"><Monitor size={24} strokeWidth={1.7} /></span>
              <span class="textos">
                <strong>{p.nombre}</strong>
                <span class="terciario">{rutaTexto(p)}</span>
              </span>
              {#if p.internet}<span class="insignia" title="Se puede entrar desde cualquier red"><Globe size={13} /></span>{/if}
              <ChevronRight size={18} class="flecha" />
            </button>
            {#if p.encender}
              <button class="pc-menu" onclick={() => llamar('encender', p.pc)} aria-label="Encender «{p.nombre}»" title="Encender"><Power size={18} /></button>
            {/if}
            <button class="pc-menu" onclick={() => abrirMenu(p)} aria-label="Opciones de «{p.nombre}»"><Ellipsis size={18} /></button>
          </div>
        {/each}
      </div>
      {#if estado.actualizacion}{@render actualizar()}{/if}
      <div class="pie">
        <Boton variante="secundario" tam="l" ancho icono={Plus} onclick={() => llamar('anadir')}>Añadir otro PC</Boton>
        {#if version}<span class="terciario diminuto version">PilotoPC {version}</span>{/if}
      </div>
    </main>

  {:else if encendiendo}
    <main class="centro" aria-live="polite">
      <div class="radar encendiendo" aria-hidden="true">
        <span class="onda"></span><span class="onda"></span><span class="onda"></span>
        <span class="baldosa grande"><Power size={38} strokeWidth={1.7} /></span>
      </div>
      <h1>Encendiendo «{nombreActual}»</h1>
      <p class="secundario">Suele tardar entre 30 segundos y 2 minutos. Entro en cuanto PilotoPC se abra.</p>
      <div class="espera-encender">
        <span class="barra-encender"><span style="width: {Math.round(avanceEncendiendo * 100)}%"></span></span>
        <span class="terciario diminuto numeros">{reloj(segundosEncendiendo)}</span>
      </div>
      <div class="pie">
        <Boton variante="fantasma" onclick={() => llamar('verLista')}>Cancelar</Boton>
      </div>
    </main>

  {:else if estado.fase === 'buscando' || estado.fase === 'conectado'}
    <main class="centro" aria-live="polite">
      <div class="radar" class:quieto={estado.fase === 'conectado'} aria-hidden="true">
        <span class="onda"></span><span class="onda"></span><span class="onda"></span>
        <span class="baldosa grande"><Monitor size={38} strokeWidth={1.6} /></span>
      </div>
      <h1>{nombreActual}</h1>
      {#if estado.fase === 'conectado'}
        <p class="secundario">Entrando…</p>
      {:else}
        <p class="secundario">{estado.paso === 'internet' ? 'Buscando por Internet…' : 'Buscando en tu WiFi…'}</p>
        <div class="pasos-ruta">
          <span class="paso" class:activo={estado.paso !== 'internet'} class:hecho={estado.paso === 'internet'}><Wifi size={14} /> WiFi</span>
          <span class="raya"></span>
          <span class="paso" class:activo={estado.paso === 'internet'}><Globe size={14} /> Internet</span>
        </div>
      {/if}
      {#if estado.fase === 'buscando' && estado.pcs.length > 1}
        <div class="pie">
          <Boton variante="fantasma" icono={Monitor} onclick={() => llamar('verLista')}>Otro PC</Boton>
        </div>
      {/if}
    </main>

  {:else if estado.fase === 'error'}
    <main class="centro" role="alert">
      <span class="anillo apagado"><IconoError size={32} strokeWidth={1.7} /></span>
      <h1>{infoError.titulo(nombreActual)}</h1>
      <p class="secundario">{estado.error?.texto ?? ''}</p>
      {#if infoError.solo}<p class="espera terciario"><span class="latido"></span> Lo vuelvo a intentar solo.</p>{/if}
      <div class="pie">
        {#if estado.error?.codigo === 'desvinculado'}
          <Boton variante="primario" tam="l" ancho icono={ScanQrCode} onclick={() => llamar('anadir')}>Volver a vincular</Boton>
          {#if estado.actual}
            <Boton variante="fantasma" ancho icono={Trash2} onclick={() => estado.actual && llamar('olvidar', estado.actual.pc)}>Olvidar «{estado.actual.nombre}»</Boton>
          {/if}
        {:else if estado.error?.codigo === 'sin_encender' || estado.error?.codigo === 'encender_wifi'}
          <Boton variante="primario" tam="l" ancho icono={RefreshCw} onclick={() => estado.actual && (estado.error?.codigo === 'encender_wifi' ? llamar('encender', estado.actual.pc) : llamar('conectar', estado.actual.pc))}>
            {estado.error?.codigo === 'encender_wifi' ? 'Ya estoy en la WiFi' : 'Entrar'}
          </Boton>
          <Boton variante="fantasma" ancho icono={Monitor} onclick={() => llamar('verLista')}>Tus PC</Boton>
        {:else}
          {#if puedeEncender && estado.actual}
            <Boton variante="primario" tam="l" ancho icono={Power} onclick={() => estado.actual && llamar('encender', estado.actual.pc)}>
              {estado.error?.codigo === 'no_enciende' ? 'Probar otra vez' : `Encender «${nombreActual}»`}
            </Boton>
          {/if}
          <Boton variante={puedeEncender ? 'secundario' : 'primario'} tam="l" ancho icono={RefreshCw} onclick={() => llamar('reintentar')}>Reintentar</Boton>
          {#if estado.pcs.length > 1}
            <Boton variante="fantasma" ancho icono={Monitor} onclick={() => llamar('verLista')}>Otro PC</Boton>
          {:else}
            <Boton variante="fantasma" ancho icono={Plus} onclick={() => llamar('anadir')}>Vincular otro PC</Boton>
          {/if}
        {/if}
      </div>
    </main>
  {/if}

  {#if menuPc}
    <div class="velo" role="presentation" onclick={cerrarMenu}></div>
    <div class="hoja" role="dialog" aria-modal="true" aria-label="Opciones de «{menuPc.nombre}»">
      <span class="asa" aria-hidden="true"></span>
      <div class="hoja-cab">
        <span class="baldosa pequena"><Monitor size={22} strokeWidth={1.7} /></span>
        <div class="textos"><strong>{menuPc.nombre}</strong><span class="terciario">{rutaTexto(menuPc)}</span></div>
      </div>
      <button class="opcion" onclick={() => { const p = menuPc; cerrarMenu(); if (p) llamar('conectar', p.pc); }}>
        <Monitor size={18} /> Entrar
      </button>
      {#if menuPc.encender}
        <button class="opcion" onclick={() => { const p = menuPc; cerrarMenu(); if (p) llamar('encender', p.pc); }}>
          <Power size={18} /> Encender
        </button>
      {/if}
      <button class="opcion peligro" class:confirmar onclick={olvidar}>
        <Trash2 size={18} /> {confirmar ? 'Pulsa otra vez para olvidarlo' : 'Olvidar este PC'}
      </button>
      {#if confirmar}<p class="terciario diminuto nota">Para volver a entrar tendrás que escanear su código otra vez.</p>{/if}
      <Boton variante="fantasma" ancho onclick={cerrarMenu}>Cancelar</Boton>
    </div>
  {/if}

  <footer class="seguro terciario diminuto" aria-hidden={estado.fase === 'bloqueado'}>
    <Lock size={11} /> Cifrado · solo tus dispositivos vinculados
  </footer>
</div>

{#snippet actualizar()}
  <div class="actualizacion">
    <span class="mini acento"><ArrowDownToLine size={17} /></span>
    <div class="textos"><strong>PilotoPC {estado.actualizacion?.versionName}</strong><span class="terciario partir">Versión nueva de la app, desde tu PC.</span></div>
    <Boton variante="primario" tam="s" onclick={() => llamar('actualizar')}>Actualizar</Boton>
  </div>
{/snippet}

<style>
  :global(html), :global(body), :global(#app) { height: 100%; }
  :global(body) { overscroll-behavior: none; -webkit-tap-highlight-color: transparent; user-select: none; }
  .app {
    position: relative; min-height: 100%; display: flex; flex-direction: column; overflow-x: hidden;
    padding: max(14px, var(--seguro-arriba)) 22px max(14px, var(--seguro-abajo));
  }
  .halo {
    position: fixed; inset: 0; pointer-events: none; z-index: 0;
    background: radial-gradient(520px 380px at 50% -8%, rgba(34, 211, 238, 0.16), transparent 70%),
      radial-gradient(420px 360px at 100% 105%, rgba(139, 92, 246, 0.14), transparent 70%);
  }
  .app > :global(*:not(.halo)) { position: relative; z-index: 1; }
  .barra { display: flex; align-items: center; min-height: 44px; }
  .marca { display: flex; align-items: center; gap: 10px; font-weight: 680; font-size: 17px; letter-spacing: -0.02em; }
  .atras {
    display: inline-flex; align-items: center; gap: 2px; margin-left: -8px; padding: 8px 10px 8px 4px; border: 0; border-radius: 12px;
    background: none; color: var(--acento); font-size: 15.5px; font-weight: 520;
  }
  .atras:active { background: var(--acento-suave); }

  .pantalla { flex: 1; display: flex; flex-direction: column; gap: 22px; padding-top: 10px; animation: aparecer var(--suave) both; }
  .centro {
    flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; gap: 12px;
    padding: 20px 4px; animation: aparecer var(--suave) both;
  }
  .centro .marca { position: absolute; top: 0; left: 0; }
  .centro p { max-width: 330px; font-size: 15px; line-height: 1.5; }
  h1 { font-size: 30px; font-weight: 700; letter-spacing: -0.035em; line-height: 1.12; }
  .titulo p { margin-top: 8px; font-size: 15.5px; line-height: 1.45; }
  .pie { display: flex; flex-direction: column; align-items: stretch; gap: 12px; margin-top: auto; padding-top: 10px; width: 100%; }
  .centro .pie { margin-top: 22px; max-width: 360px; }

  /* dibujo móvil ↔ PC */
  .dibujo { display: flex; align-items: center; justify-content: center; gap: 0; padding: 26px 0 4px; }
  .baldosa {
    display: grid; place-items: center; width: 64px; height: 64px; border-radius: 20px; color: var(--acento);
    background: linear-gradient(160deg, rgba(34, 211, 238, 0.16), rgba(139, 92, 246, 0.14)); border: 1px solid rgba(34, 211, 238, 0.25);
    box-shadow: 0 0 40px -10px rgba(34, 211, 238, 0.5), 0 1px 0 rgba(255, 255, 255, 0.06) inset;
  }
  .baldosa.grande { width: 84px; height: 84px; border-radius: 26px; }
  .baldosa.pequena { width: 46px; height: 46px; border-radius: 14px; flex: none; box-shadow: none; }
  .enlace { position: relative; width: 74px; height: 2px; background: linear-gradient(90deg, rgba(34, 211, 238, 0.5), rgba(139, 92, 246, 0.5)); }
  .chispa {
    position: absolute; top: -3px; left: 0; width: 8px; height: 8px; border-radius: 50%; background: #fff;
    box-shadow: 0 0 12px 3px rgba(34, 211, 238, 0.8); animation: chispa 1.8s cubic-bezier(0.5, 0, 0.5, 1) infinite;
  }
  @keyframes chispa { 0% { left: -4px; opacity: 0; } 15% { opacity: 1; } 85% { opacity: 1; } 100% { left: calc(100% - 4px); opacity: 0; } }

  .pasos { list-style: none; margin: 0; padding: 16px 18px; display: flex; flex-direction: column; gap: 14px; border-radius: 20px;
    background: var(--superficie); border: 1px solid var(--borde); font-size: 15px; line-height: 1.45; color: var(--texto-2); }
  .pasos li { display: flex; gap: 12px; align-items: flex-start; }
  .pasos strong { color: var(--texto); font-weight: 600; }
  .n { flex: none; display: grid; place-items: center; width: 24px; height: 24px; border-radius: 50%; font-size: 12.5px; font-weight: 650;
    background: var(--acento-suave); color: var(--acento); }

  .enlace-texto { display: inline-flex; align-items: center; justify-content: center; gap: 8px; padding: 10px; border: 0; background: none;
    color: var(--texto-2); font-size: 14.5px; border-radius: 12px; }
  .enlace-texto:active { color: var(--texto); background: var(--superficie-2); }
  .enlace-texto.pequeno { padding: 4px 6px; font-size: 13px; color: var(--acento); }
  .aviso-error { display: flex; gap: 10px; align-items: flex-start; padding: 12px 14px; border-radius: 14px; background: var(--error-suave);
    color: #fecaca; font-size: 14px; line-height: 1.45; }
  .aviso-error :global(svg) { flex: none; margin-top: 2px; color: var(--error); }

  /* manual */
  .bloque { display: flex; flex-direction: column; gap: 10px; }
  .bloque-cab { display: flex; justify-content: space-between; align-items: center; font-size: 13px; font-weight: 600; color: var(--texto-3);
    text-transform: uppercase; letter-spacing: 0.05em; }
  .buscando-wifi { display: inline-flex; align-items: center; gap: 6px; text-transform: none; letter-spacing: 0; font-weight: 500; color: var(--texto-2); }
  .lista { display: flex; flex-direction: column; gap: 8px; }
  .fila { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-radius: 16px; border: 1px solid var(--borde);
    background: var(--superficie); color: var(--texto); text-align: left; transition: border-color var(--rapido), background var(--rapido); }
  .fila.elegida { border-color: rgba(34, 211, 238, 0.55); background: rgba(34, 211, 238, 0.07); box-shadow: var(--brillo); }
  .mini { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 11px; background: var(--superficie-3); color: var(--texto-2); flex: none; }
  .mini.acento { background: var(--acento-suave); color: var(--acento); }
  .textos { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
  .textos strong { font-weight: 600; font-size: 15.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .textos span { font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .marca-radio { width: 20px; height: 20px; border-radius: 50%; border: 2px solid var(--borde-2); flex: none; }
  .fila.elegida .marca-radio { border: 6px solid var(--acento); }
  .nada { display: flex; gap: 12px; align-items: flex-start; padding: 14px; border-radius: 16px; background: var(--superficie);
    border: 1px dashed var(--borde-2); color: var(--texto-3); font-size: 14px; line-height: 1.45; }
  .nada :global(svg) { flex: none; margin-top: 1px; }
  .codigo { width: 100%; padding: 16px; border-radius: 16px; border: 1px solid var(--borde-2); background: var(--superficie); color: var(--texto);
    font: 600 26px/1 var(--mono); letter-spacing: 0.16em; text-align: center; text-transform: uppercase; outline: none; user-select: text; }
  .codigo:focus { border-color: rgba(34, 211, 238, 0.6); box-shadow: var(--anillo); }
  .codigo:disabled { opacity: 0.45; }
  .codigo::placeholder { color: var(--texto-3); opacity: 0.5; }

  /* lista de PC */
  .pcs { display: flex; flex-direction: column; gap: 10px; }
  .pc { display: flex; align-items: stretch; border-radius: 20px; background: var(--superficie); border: 1px solid var(--borde);
    box-shadow: var(--sombra); overflow: hidden; }
  .pc-entrar { flex: 1; min-width: 0; display: flex; align-items: center; gap: 14px; padding: 14px 6px 14px 14px; border: 0; background: none;
    color: var(--texto); text-align: left; }
  .pc-entrar:active, .pc-menu:active { background: var(--superficie-2); }
  .pc-entrar :global(.flecha) { color: var(--texto-3); flex: none; }
  .pc-menu { flex: none; width: 48px; border: 0; border-left: 1px solid var(--borde); background: none; color: var(--texto-3); }
  .insignia { display: grid; place-items: center; width: 24px; height: 24px; border-radius: 8px; background: var(--acento-suave); color: var(--acento); flex: none; }
  .version { text-align: center; }

  /* buscando */
  .radar { position: relative; display: grid; place-items: center; width: 200px; height: 200px; margin-bottom: 4px; }
  .onda { position: absolute; inset: 58px; border-radius: 50%; border: 1.5px solid rgba(34, 211, 238, 0.55); animation: onda 2.4s ease-out infinite; }
  .onda:nth-child(2) { animation-delay: 0.8s; }
  .onda:nth-child(3) { animation-delay: 1.6s; }
  .radar.quieto .onda { animation-duration: 1.2s; border-color: rgba(52, 211, 153, 0.6); }
  @keyframes onda { from { transform: scale(0.9); opacity: 0.9; } to { transform: scale(2.3); opacity: 0; } }
  .pasos-ruta { display: flex; align-items: center; gap: 8px; margin-top: 6px; }
  .paso { display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 99px; font-size: 13px; font-weight: 560;
    background: var(--superficie-2); color: var(--texto-3); border: 1px solid var(--borde); transition: all var(--suave); }
  .paso.activo { color: var(--acento); border-color: rgba(34, 211, 238, 0.45); background: var(--acento-suave); box-shadow: var(--brillo); }
  .paso.hecho { color: var(--texto-2); text-decoration: line-through; text-decoration-color: var(--texto-3); }
  .raya { width: 22px; height: 1.5px; background: var(--borde-2); }

  .radar.encendiendo .onda { border-color: rgba(52, 211, 153, 0.6); }
  .radar.encendiendo .baldosa { color: var(--ok); border-color: rgba(52, 211, 153, 0.35); box-shadow: 0 0 40px -10px rgba(52, 211, 153, 0.6); }
  .espera-encender { display: flex; align-items: center; gap: 12px; width: 100%; max-width: 280px; margin-top: 6px; }
  .barra-encender { flex: 1; height: 4px; border-radius: 4px; background: var(--superficie-3); overflow: hidden; }
  .barra-encender span { display: block; height: 100%; border-radius: 4px; background: linear-gradient(90deg, var(--acento), var(--ok));
    transition: width 1s linear; }
  .anillo { display: grid; place-items: center; width: 84px; height: 84px; border-radius: 28px; margin-bottom: 6px;
    background: var(--acento-suave); color: var(--acento); box-shadow: 0 0 50px -10px rgba(34, 211, 238, 0.5); }
  .anillo.apagado { background: var(--superficie-3); color: var(--texto-2); box-shadow: none; }
  .huella { position: relative; display: grid; place-items: center; width: 116px; height: 116px; margin: 10px 0 8px; border-radius: 38px;
    border: 1px solid rgba(34, 211, 238, 0.3); background: linear-gradient(160deg, rgba(34, 211, 238, 0.14), rgba(139, 92, 246, 0.14));
    color: var(--acento); isolation: isolate; }
  .huella::before { content: ''; position: absolute; inset: -46px; z-index: -1; border-radius: 50%; pointer-events: none;
    background: radial-gradient(closest-side, rgba(34, 211, 238, 0.32), rgba(139, 92, 246, 0.12) 60%, transparent);
    animation: respirar 2.8s ease-in-out infinite; }
  .huella:active { transform: scale(0.96); }
  @keyframes respirar { 50% { opacity: 0.45; transform: scale(0.92); } }
  :global(.gira) { animation: girar 1s linear infinite; }
  @keyframes girar { to { transform: rotate(360deg); } }
  .espera { display: inline-flex; align-items: center; gap: 8px; font-size: 13px !important; }
  .latido { width: 8px; height: 8px; border-radius: 50%; background: var(--aviso); animation: latido 1.4s ease-in-out infinite; }

  .partir { white-space: normal !important; }
  .actualizacion { display: flex; align-items: center; gap: 12px; padding: 12px 12px 12px 14px; border-radius: 18px;
    background: var(--superficie); border: 1px solid rgba(34, 211, 238, 0.3); box-shadow: var(--brillo); }

  /* hoja de opciones */
  .velo { position: fixed !important; inset: 0; background: rgba(4, 6, 10, 0.6); backdrop-filter: blur(4px); z-index: 20 !important;
    animation: aparecer var(--rapido) both; }
  .hoja { position: fixed !important; left: 0; right: 0; bottom: 0; z-index: 21 !important; display: flex; flex-direction: column; gap: 6px;
    padding: 10px 18px max(18px, var(--seguro-abajo)); border-radius: 26px 26px 0 0; background: var(--superficie-2);
    border-top: 1px solid var(--borde-2); animation: subir var(--suave) both; }
  @keyframes subir { from { transform: translateY(100%); } }
  .asa { align-self: center; width: 38px; height: 4px; border-radius: 4px; background: var(--borde-2); margin-bottom: 8px; }
  .hoja-cab { display: flex; align-items: center; gap: 12px; padding: 4px 2px 12px; border-bottom: 1px solid var(--borde); margin-bottom: 4px; }
  .opcion { display: flex; align-items: center; gap: 12px; padding: 14px 10px; border: 0; border-radius: 14px; background: none;
    color: var(--texto); font-size: 15.5px; text-align: left; }
  .opcion:active { background: var(--superficie-3); }
  .opcion.peligro { color: var(--error); }
  .opcion.confirmar { background: var(--error-suave); font-weight: 600; }
  .nota { padding: 0 10px 6px; }

  .seguro { display: flex; justify-content: center; align-items: center; gap: 6px; padding-top: 14px; }
  .pc-menu + .pc-menu { border-left: 1px solid var(--borde); }
  .app[data-fase='buscando'] .seguro, .app[data-fase='conectado'] .seguro, .app[data-fase='vinculando'] .seguro { visibility: hidden; }

  @media (min-width: 640px) {
    .pantalla, .centro { width: 100%; max-width: 520px; margin: 0 auto; }
    .barra { width: 100%; max-width: 520px; margin: 0 auto; }
  }
  @media (prefers-reduced-motion: reduce) {
    .onda, .chispa, .huella, .latido { animation: none; }
  }
</style>
