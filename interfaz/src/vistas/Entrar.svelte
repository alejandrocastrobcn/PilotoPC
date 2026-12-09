<script lang="ts">
  import { Link, KeyRound, WifiOff, PowerOff, RefreshCw, LogOut, MonitorX, Delete, ExternalLink, Smartphone, Download } from '@lucide/svelte';
  import { onMount } from 'svelte';
  import Interruptor from '../lib/ui/Interruptor.svelte';
  import { tienda } from '../lib/tienda.svelte';
  import { conexion } from '../lib/api';
  import Logo from '../lib/Logo.svelte';
  import Boton from '../lib/ui/Boton.svelte';
  import Campo from '../lib/ui/Campo.svelte';

  const ALFABETO = '23456789ABCDEFGHJKMNPQRSTUVWXYZ';

  function nombrePorDefecto(): string {
    const ua = navigator.userAgent;
    const so = /Windows/.test(ua) ? 'Windows' : /Android/.test(ua) ? 'Android' : /Mac/.test(ua) ? 'Mac' : /Linux/.test(ua) ? 'Linux' : '';
    const nav = /Edg\//.test(ua) ? 'Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : 'Navegador';
    return so ? `${nav} en ${so}` : nav;
  }

  /** Acepta «ABCD-2345», «abcd2345», el código largo o el enlace del QR «pilotopc://vincular#…». */
  function extraerCodigo(crudo: string): string {
    const t = crudo.trim();
    const m = t.match(/vincular#([A-Za-z0-9_-]+)/);
    if (m) {
      try {
        const b = m[1].replace(/-/g, '+').replace(/_/g, '/');
        const d = JSON.parse(decodeURIComponent(escape(atob(b + '='.repeat((4 - (b.length % 4)) % 4)))));
        if (d?.codigo) return d.codigo;
      } catch { /* no era un enlace válido */ }
    }
    return t;
  }

  const inicial = conexion.codigoPendiente || (new URLSearchParams(location.search).get('codigo') ?? '');
  let recordar = $state(true);
  /** Si se entró desde el lanzador, volver a él (encuentra la dirección nueva del PC y vuelve a vincular). */
  const lanzador = conexion.lanzador;
  let codigo = $state(inicial ? formatear(inicial) : '');
  let nombre = $state(nombrePorDefecto());
  let error = $state<string | null>(null);
  let enviando = $state(false);

  function formatear(v: string): string {
    if (v.length > 12 || /[a-z0-9_-]{16,}|vincular#/i.test(v)) return v.trim();   // código largo o enlace: tal cual
    const limpio = v.toUpperCase().split('').filter((c) => ALFABETO.includes(c)).join('').slice(0, 8);
    return limpio.length > 4 ? `${limpio.slice(0, 4)}-${limpio.slice(4)}` : limpio;
  }

  const listo = $derived(codigo.replace('-', '').length === 8 || codigo.length > 12);

  async function vincular(e?: SubmitEvent) {
    e?.preventDefault();
    if (!listo || enviando) return;
    enviando = true;
    error = null;
    error = await tienda.vincular(extraerCodigo(codigo), nombre, recordar);
    enviando = false;
  }
  // enlace con el código dentro («#vincular=…»): se canjea solo
  onMount(() => {
    if (conexion.codigoPendiente && tienda.fase === 'entrar' && listo) {
      conexion.codigoPendiente = '';
      vincular();
    }
  });

  // ---- La app de Android 1.x (abría esta página en su WebView) y móviles Android en la WiFi ----
  const appAntigua = /PilotoPCApp\/1\./.test(navigator.userAgent);
  const enAndroid = /Android/.test(navigator.userAgent) && !conexion.android;
  /** Versión de la app que ofrece este PC (solo se anuncia en la WiFi: por Internet no hay descarga). */
  let apk = $state<string | null>(null);
  let conCodigo = $state(!appAntigua);
  onMount(() => {
    if (!enAndroid) return;
    fetch('/api/hola', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => { apk = d?.app_android?.versionName ?? null; })
      .catch(() => {});
  });
  const descargarApp = () => { location.href = '/app.apk'; };

  // ---- PIN ----
  let pin = $state('');
  let errorPin = $state<string | null>(null);
  let comprobando = $state(false);
  let agitar = $state(false);

  async function enviarPin() {
    if (pin.length !== 6 || comprobando) return;
    comprobando = true;
    errorPin = await tienda.enviarPin(pin);
    comprobando = false;
    if (errorPin) {
      pin = '';
      agitar = true;
      setTimeout(() => (agitar = false), 450);
    }
  }
  function tecla(n: string) {
    if (comprobando) return;
    errorPin = null;
    if (n === '⌫') pin = pin.slice(0, -1);
    else if (pin.length < 6) pin += n;
    if (pin.length === 6) enviarPin();
  }
  function alTeclado(e: KeyboardEvent) {
    if (tienda.fase !== 'pin') return;
    if (/^[0-9]$/.test(e.key)) tecla(e.key);
    else if (e.key === 'Backspace') tecla('⌫');
  }

  let reintentando = $state(false);
  async function reintentar() {
    reintentando = true;
    await tienda.comprobarSesion();
    setTimeout(() => (reintentando = false), 600);
  }
</script>

<svelte:window onkeydown={alTeclado} />

<div class="entrar">
  <div class="halo"></div>
  <div class="tarjeta">
    <div class="marca">
      <Logo tam={52} />
      <span>PilotoPC</span>
    </div>

    {#if tienda.fase === 'cargando'}
      <p class="secundario centro cargando">Conectando…</p>

    {:else if tienda.fase === 'entrar' && !conCodigo}
      <div class="columna centro">
        <div class="titulo">
          <span class="icono"><Smartphone size={20} /></span>
          <h2>Tu PC ya tiene PilotoPC 2.0</h2>
          <p class="secundario">
            Instala la app nueva del móvil: entra en tu PC <strong>desde cualquier red</strong>, con tu <strong>huella</strong>,
            y puedes ver y manejar su pantalla.
          </p>
        </div>
        <ol class="pasos">
          <li>Descárgala e instálala (se pone encima de esta).</li>
          <li>Ábrela y escanea el código QR que te enseña el PC en <strong>Dispositivos › Vincular un móvil</strong>.</li>
        </ol>
        {#if apk}
          <Boton variante="primario" tam="l" ancho icono={Download} onclick={descargarApp}>Descargar la app {apk}</Boton>
        {:else}
          <p class="terciario diminuto">Pídesela al PC: PilotoPC › Dispositivos › Vincular un móvil.</p>
        {/if}
        <button class="enlace" onclick={() => (conCodigo = true)}><Link size={14} /> Prefiero vincular esta app con un código</button>
      </div>

    {:else if tienda.fase === 'entrar'}
      <form onsubmit={vincular} class="columna">
        <div class="titulo">
          <span class="icono"><Link size={20} /></span>
          <h2>Vincula este navegador</h2>
          <p class="secundario">
            En tu PC abre PilotoPC › <strong>Dispositivos</strong> › <strong>Vincular un navegador</strong> y escribe aquí el código.
          </p>
        </div>
        <input
          class="codigo mono" placeholder="XXXX-XXXX" autocomplete="off" autocapitalize="characters" spellcheck="false"
          aria-label="Código de vinculación" value={codigo}
          oninput={(e) => { codigo = formatear(e.currentTarget.value); e.currentTarget.value = codigo; error = null; }}
        />
        <Campo etiqueta="Nombre de este dispositivo" bind:valor={nombre} marcador="Mi portátil" />
        <div class="recordar">
          <div>
            <strong>Recordar este ordenador</strong>
            <span class="terciario diminuto">Apágalo si es un ordenador compartido: la sesión se borra al cerrar la pestaña.</span>
          </div>
          <Interruptor activo={recordar} alCambiar={(v) => (recordar = v)} nombre="Recordar este ordenador" />
        </div>
        {#if error}<p class="error-texto" role="alert">{error}</p>{/if}
        <Boton variante="primario" tam="l" tipo="submit" ancho cargando={enviando} deshabilitado={!listo}>Vincular</Boton>
        <p class="terciario diminuto centro">El código sirve una sola vez y caduca a los 5 minutos.</p>
        {#if lanzador}
          <a class="enlace centrado" href={lanzador}><ExternalLink size={14} /> Volver al lanzador y escanear con el móvil</a>
        {/if}
        {#if apk && !appAntigua}
          <button type="button" class="enlace centrado" onclick={descargarApp}>
            <Smartphone size={14} /> ¿Es tu móvil? Usa la app PilotoPC
          </button>
        {/if}
      </form>

    {:else if tienda.fase === 'pin'}
      <div class="columna centro">
        <div class="titulo">
          <span class="icono"><KeyRound size={20} /></span>
          <h2>Escribe el PIN</h2>
          <p class="secundario">Lo ves en el PC, en <strong>Dispositivos</strong>. Se pide una vez al día en cada navegador.</p>
        </div>
        <div class="puntos" class:agitar aria-label="{pin.length} de 6 cifras">
          {#each Array(6) as _, i}<span class:lleno={i < pin.length}></span>{/each}
        </div>
        {#if errorPin}<p class="error-texto" role="alert">{errorPin}</p>{/if}
        <div class="teclado">
          {#each ['1', '2', '3', '4', '5', '6', '7', '8', '9', '', '0', '⌫'] as n}
            {#if n}
              <button onclick={() => tecla(n)} aria-label={n === '⌫' ? 'Borrar' : n} disabled={comprobando}>
                {#if n === '⌫'}<Delete size={20} />{:else}{n}{/if}
              </button>
            {:else}<span></span>{/if}
          {/each}
        </div>
        <button class="enlace" onclick={() => tienda.salirDeEsteDispositivo()}><LogOut size={14} /> Olvidar este navegador</button>
      </div>

    {:else if tienda.fase === 'remoto_off'}
      <div class="columna centro">
        <div class="titulo">
          <span class="icono aviso"><PowerOff size={20} /></span>
          <h2>El acceso remoto está apagado</h2>
          <p class="secundario">Enciéndelo en el PC: icono de PilotoPC junto al reloj › <strong>Acceso desde el móvil</strong>. Me conecto solo en cuanto lo actives.</p>
        </div>
        <Boton icono={RefreshCw} cargando={reintentando} onclick={reintentar}>Volver a probar</Boton>
      </div>

    {:else if tienda.fase === 'sin_conexion'}
      <div class="columna centro">
        <div class="titulo">
          <span class="icono aviso"><WifiOff size={20} /></span>
          <h2>No encuentro tu PC</h2>
          <p class="secundario">¿Está encendido y con PilotoPC abierto? Sigo intentándolo yo solo.</p>
        </div>
        <Boton icono={RefreshCw} cargando={reintentando} onclick={reintentar}>Volver a probar</Boton>
        {#if lanzador}
          <a class="enlace" href={lanzador}><ExternalLink size={14} /> Buscar mi PC desde el lanzador</a>
        {/if}
        {#if conexion.tipo === 'dispositivo' && !conexion.android}
          <button class="enlace" onclick={() => tienda.salirDeEsteDispositivo()}><LogOut size={14} /> Vincular con otro PC</button>
        {/if}
      </div>

    {:else if tienda.fase === 'local_caducado'}
      <div class="columna centro">
        <div class="titulo">
          <span class="icono aviso"><MonitorX size={20} /></span>
          <h2>Esta ventana ya no vale</h2>
          <p class="secundario">PilotoPC se ha reiniciado. Ábrelo otra vez desde el icono junto al reloj.</p>
        </div>
        <Boton icono={RefreshCw} onclick={() => location.reload()}>Recargar</Boton>
      </div>
    {/if}
  </div>
</div>

<style>
  .entrar {
    position: relative; display: grid; place-items: center; min-height: 100%; padding: 24px 18px calc(24px + var(--seguro-abajo));
    overflow: auto;
  }
  .halo {
    position: fixed; inset: 0; pointer-events: none;
    background: radial-gradient(600px 400px at 50% 0%, rgba(34, 211, 238, 0.12), transparent 70%),
      radial-gradient(500px 400px at 85% 100%, rgba(139, 92, 246, 0.1), transparent 70%);
  }
  .tarjeta {
    position: relative; width: min(420px, 100%); display: flex; flex-direction: column; gap: 26px; padding: 32px 28px;
    border-radius: 28px; background: rgba(19, 22, 30, 0.82); border: 1px solid var(--borde-2);
    box-shadow: 0 30px 80px -30px rgba(0, 0, 0, 0.8); backdrop-filter: blur(20px); animation: aparecer var(--suave) both;
  }
  .marca { display: flex; flex-direction: column; align-items: center; gap: 10px; font-weight: 680; font-size: 20px; letter-spacing: -0.02em; }
  .columna { gap: 16px; }
  .centro { text-align: center; align-items: center; }
  .titulo { display: flex; flex-direction: column; align-items: center; gap: 8px; text-align: center; }
  .titulo p { font-size: 14px; line-height: 1.5; }
  .titulo strong { color: var(--texto); font-weight: 600; }
  .icono {
    display: grid; place-items: center; width: 44px; height: 44px; border-radius: 14px; background: var(--acento-suave);
    color: var(--acento); margin-bottom: 4px;
  }
  .icono.aviso { background: var(--aviso-suave); color: var(--aviso); }
  .codigo {
    width: 100%; height: 64px; border-radius: var(--radio); border: 1px solid var(--borde-2); background: var(--fondo);
    text-align: center; font-size: 28px; font-weight: 600; letter-spacing: 0.18em; color: var(--texto);
    transition: border-color var(--rapido), box-shadow var(--rapido);
  }
  .codigo::placeholder { color: var(--texto-3); opacity: 0.5; }
  .codigo:focus { border-color: var(--acento); box-shadow: var(--anillo); }
  .error-texto { color: var(--error); font-size: 13.5px; text-align: center; }
  .cargando { animation: latido 1.4s ease-in-out infinite; }

  .puntos { display: flex; gap: 14px; justify-content: center; margin: 6px 0; }
  .puntos span { width: 14px; height: 14px; border-radius: 50%; border: 2px solid var(--borde-2); transition: all var(--rapido); }
  .puntos span.lleno { background: var(--degradado); border-color: transparent; box-shadow: 0 0 12px rgba(34, 211, 238, 0.6); }
  .agitar { animation: agitar 420ms cubic-bezier(0.36, 0.07, 0.19, 0.97); }
  @keyframes agitar {
    10%, 90% { transform: translateX(-2px); } 20%, 80% { transform: translateX(4px); }
    30%, 50%, 70% { transform: translateX(-8px); } 40%, 60% { transform: translateX(8px); }
  }
  .teclado { display: grid; grid-template-columns: repeat(3, 72px); gap: 14px; justify-content: center; }
  .teclado button {
    width: 72px; height: 72px; border-radius: 50%; border: 1px solid var(--borde); background: var(--superficie-2);
    font-size: 26px; font-weight: 500; display: grid; place-items: center; transition: background var(--rapido), transform 80ms;
  }
  .teclado button:hover { background: var(--superficie-3); }
  .teclado button:active { transform: scale(0.94); background: var(--acento-suave); }
  .enlace {
    display: inline-flex; align-items: center; gap: 6px; border: 0; background: none; color: var(--texto-3); font-size: 13px;
    padding: 6px 10px; border-radius: 8px;
  }
  .enlace:hover { color: var(--texto); background: var(--superficie-2); }
  .enlace.centrado { align-self: center; text-decoration: none; }
  .pasos {
    margin: 0; padding: 14px 16px 14px 34px; border-radius: var(--radio); background: var(--superficie-2);
    border: 1px solid var(--borde); text-align: left; font-size: 14px; line-height: 1.5; color: var(--texto-2);
    display: flex; flex-direction: column; gap: 6px;
  }
  .pasos strong { color: var(--texto); font-weight: 600; }
  .recordar {
    display: flex; align-items: center; gap: 14px; justify-content: space-between; padding: 12px 14px;
    border-radius: var(--radio); background: var(--superficie-2); border: 1px solid var(--borde);
  }
  .recordar div { display: flex; flex-direction: column; gap: 3px; }
  .recordar strong { font-size: 14px; font-weight: 560; }
  @media (max-width: 400px) { .teclado { grid-template-columns: repeat(3, 64px); } .teclado button { width: 64px; height: 64px; } }
</style>
