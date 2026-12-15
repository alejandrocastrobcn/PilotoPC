<script lang="ts">
  // Encender el PC desde el móvil (Wake-on-LAN): qué falta en este PC y un botón para preparar Windows.
  import { CircleCheck, CircleAlert, CircleX, CircleHelp, RefreshCw, ShieldCheck, Power, Cable, Wifi, Copy, Cpu, KeyRound } from '@lucide/svelte';
  import { onMount } from 'svelte';
  import { get, post, ErrorApi } from '../../lib/api';
  import { tienda } from '../../lib/tienda.svelte';
  import Tarjeta from '../../lib/ui/Tarjeta.svelte';
  import Boton from '../../lib/ui/Boton.svelte';
  import Hoja from '../../lib/ui/Hoja.svelte';

  interface Comprobacion { id: string; ok: boolean | null; titulo: string; texto: string }
  interface TarjetaRed { nombre: string; descripcion?: string; mac: string; ip: string; difusion: string; tipo: 'cable' | 'wifi' | 'otro' }
  interface Estado {
    windows: boolean; tarjeta: TarjetaRed | null; comprobaciones: Comprobacion[]; listo: boolean; falta_preparar: boolean;
    preparando: boolean;
  }

  let estado = $state<Estado | null>(null);
  let cargando = $state(false);
  let preparando = $state(false);
  let error = $state<string | null>(null);
  let hojaBios = $state(false);
  let hojaEntrar = $state(false);
  let activando = $state(false);

  async function abrirSolo() {
    activando = true;
    const err = await tienda.cambiarAjuste('general', 'iniciar_con_windows', true);
    activando = false;
    if (err) tienda.avisar('error', 'No se pudo activar', err);
    await cargar(true);
  }

  async function cargar(fresco = false) {
    cargando = true;
    try {
      estado = await get<Estado>('/api/encender' + (fresco ? '?fresco=1' : ''));
      error = null;
    } catch (e) {
      error = (e as Error).message;
    } finally {
      cargando = false;
    }
  }

  async function preparar() {
    preparando = true;
    try {
      const r = await post<{ ok: boolean; cancelado?: boolean; error?: string; fallos?: string[]; estado?: Estado }>('/api/encender/preparar');
      if (r.estado) estado = r.estado;
      if (r.ok) tienda.avisar('ok', 'Windows preparado', 'La tarjeta de red ya puede encender el PC.');
      else tienda.avisar('aviso', r.cancelado ? 'Sin permiso de administrador' : 'No se pudo preparar todo', r.error ?? r.fallos?.join(' · '));
    } catch (e) {
      const d = e instanceof ErrorApi ? (e.datos as { estado?: Estado; fallos?: string[] } | undefined) : undefined;
      if (d?.estado) estado = d.estado;
      tienda.avisar('error', 'No se pudo preparar Windows', d?.fallos?.join(' · ') || (e as Error).message, 8000);
    } finally {
      preparando = false;
    }
  }

  function copiar(t: string) {
    navigator.clipboard?.writeText(t).then(() => tienda.avisar('ok', 'Copiado', t), () => {});
  }

  onMount(() => {
    cargar();
  });

  const tarjeta = $derived(estado?.tarjeta ?? null);
</script>

<Tarjeta titulo="Encender el PC desde el móvil"
  subtitulo="Con el PC apagado, abre la app del móvil en la WiFi de casa y pulsa «Encender».">
  {#snippet acciones()}
    <button class="mini" onclick={() => cargar(true)} disabled={cargando} title="Comprobar otra vez" aria-label="Comprobar otra vez">
      <RefreshCw size={15} class={cargando ? 'gira' : ''} />
    </button>
  {/snippet}

  {#if error && !estado}
    <p class="terciario pequeno">{error}</p>
  {:else if !estado}
    <p class="terciario pequeno">Comprobando la tarjeta de red…</p>
  {:else}
    <ul class="lista">
      {#each estado.comprobaciones as c (c.id)}
        <li class:bien={c.ok === true} class:mal={c.ok === false}>
          <span class="icono">
            {#if c.ok === true}<CircleCheck size={19} />
            {:else if c.ok === false}{#if c.id === 'cable'}<CircleAlert size={19} />{:else}<CircleX size={19} />{/if}
            {:else}<CircleHelp size={19} />{/if}
          </span>
          <span class="textos">
            <strong>{c.titulo}</strong>
            <span class="secundario pequeno">{c.texto}</span>
          </span>
          {#if c.id === 'bios'}
            <Boton tam="s" variante="fantasma" icono={Cpu} onclick={() => (hojaBios = true)}>Cómo</Boton>
          {:else if c.id === 'arranque' && c.ok === null}
            <Boton tam="s" variante="fantasma" icono={KeyRound} onclick={() => (hojaEntrar = true)}>Cómo</Boton>
          {:else if c.id === 'arranque' && c.ok === false && tienda.esLocal}
            <Boton tam="s" variante="fantasma" cargando={activando} onclick={abrirSolo}>Activar</Boton>
          {/if}
        </li>
      {/each}
    </ul>

    {#if tarjeta}
      <div class="tarjeta-red terciario diminuto">
        {#if tarjeta.tipo === 'wifi'}<Wifi size={13} />{:else}<Cable size={13} />{/if}
        <span class="nombre">{tarjeta.descripcion || tarjeta.nombre}</span>
        <button class="mac mono" onclick={() => copiar(tarjeta.mac)} title="Copiar la dirección MAC">{tarjeta.mac}<Copy size={11} /></button>
      </div>
    {/if}

    {#if estado.windows && estado.falta_preparar}
      <div class="accion">
        {#if tienda.esLocal}
          <Boton variante="primario" icono={ShieldCheck} cargando={preparando || estado.preparando} onclick={preparar}>Preparar Windows</Boton>
          <span class="terciario diminuto">Windows te pedirá permiso de administrador. La red se cortará un par de segundos.</span>
        {:else}
          <span class="terciario pequeno">Pulsa «Preparar Windows» desde el propio PC (Windows pide permiso en su pantalla).</span>
        {/if}
      </div>
    {/if}

    <div class="probar">
      <Power size={15} />
      <span class="secundario pequeno">
        {#if estado.listo}Pruébalo:{:else}Cuando esté todo:{/if}
        apaga el PC y, en la app del móvil (2.1.0 o más nueva), toca el botón de encender <Power size={12} class="en-linea" /> junto al PC.
        El móvil aprende a encenderlo la primera vez que entra con el PC encendido.
      </span>
    </div>
  {/if}
</Tarjeta>

<Hoja bind:abierta={hojaBios} titulo="Activarlo en la BIOS" ancho={540}
  subtitulo="Solo una vez. La BIOS es la configuración de la placa base, lo que ves antes de que arranque Windows.">
  <ol class="pasos">
    <li>Reinicia el PC y, nada más encenderse, pulsa varias veces <kbd>Supr</kbd> o <kbd>F2</kbd> (en algunos portátiles, <kbd>F10</kbd> o <kbd>Esc</kbd>).</li>
    <li>En los menús de energía (<em>Power</em>, <em>APM</em>, <em>ACPI</em> o <em>Advanced</em>) busca la opción de encender por red y ponla en <strong>Enabled</strong>.</li>
    <li>Si ves <strong>ErP</strong> o <strong>Deep Sleep</strong>, ponla en <strong>Disabled</strong>: si no, la tarjeta de red se queda sin corriente al apagar.</li>
    <li>Guarda y sal (casi siempre <kbd>F10</kbd>).</li>
  </ol>
  <table class="marcas">
    <thead><tr><th>Marca</th><th>Cómo se llama</th></tr></thead>
    <tbody>
      <tr><td>ASUS</td><td>APM › Power On By PCI-E · ErP Ready: Disabled</td></tr>
      <tr><td>MSI</td><td>Wake Up Event Setup › Resume By PCI-E Device · ErP Ready: Disabled</td></tr>
      <tr><td>Gigabyte</td><td>Platform Power › Wake on LAN · ErP: Disabled</td></tr>
      <tr><td>ASRock</td><td>ACPI › PCIE Devices Power On · Deep Sleep: Disabled</td></tr>
      <tr><td>Dell</td><td>Power Management › Wake on LAN · Deep Sleep Control: Disabled</td></tr>
      <tr><td>HP</td><td>Power › S5 Wake on LAN</td></tr>
      <tr><td>Lenovo</td><td>Power › Wake on LAN</td></tr>
    </tbody>
  </table>
  <p class="terciario pequeno">Si no encuentras la opción, dime la marca y el modelo de tu placa base o portátil.</p>
</Hoja>

<Hoja bind:abierta={hojaEntrar} titulo="Que Windows entre solo al encender" ancho={520}
  subtitulo="PilotoPC se abre cuando entras en tu cuenta. Si Windows pide contraseña o PIN al arrancar, el móvil encenderá el PC pero no podrá conectar hasta que alguien la ponga.">
  <ol class="pasos">
    <li>Descarga <strong>Autologon</strong>, una herramienta oficial y gratuita de Microsoft (Sysinternals): búscala como «Autologon Sysinternals» en la web de Microsoft.</li>
    <li>Ábrela, escribe la contraseña de tu cuenta de Windows (la de la cuenta Microsoft, si usas una) y pulsa <strong>Enable</strong>. Guarda la contraseña cifrada, no a la vista.</li>
    <li>Reinicia para comprobarlo: debería llegar al escritorio sin pedir nada, y PilotoPC aparecerá junto al reloj.</li>
  </ol>
  <p class="aviso-entrar pequeno">⚠️ Así, cualquiera que encienda el PC con sus manos entrará en tu cuenta. Si prefieres no hacerlo, el PC se encenderá igual y bastará con poner la contraseña delante de él.</p>
  <p class="terciario pequeno">Para quitarlo, vuelve a abrir Autologon y pulsa <strong>Disable</strong>.</p>
</Hoja>

<style>
  .aviso-entrar { padding: 10px 12px; border-radius: 12px; background: var(--superficie-2); color: var(--texto-2); line-height: 1.45; margin-bottom: 10px; }
  .lista { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
  .lista li { display: flex; align-items: flex-start; gap: 12px; padding: 10px 2px; border-bottom: 1px solid var(--borde); }
  .lista li:last-child { border-bottom: 0; }
  .icono { flex: none; color: var(--texto-3); margin-top: 1px; }
  .bien .icono { color: var(--ok); }
  .mal .icono { color: var(--aviso); }
  .textos { display: flex; flex-direction: column; gap: 2px; flex: 1; min-width: 0; }
  .textos strong { font-weight: 600; font-size: 14.5px; }
  .tarjeta-red { display: flex; align-items: center; gap: 8px; margin-top: 10px; flex-wrap: wrap; }
  .tarjeta-red .nombre { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 60%; }
  .mac { display: inline-flex; align-items: center; gap: 5px; padding: 2px 6px; border: 0; border-radius: 6px; background: var(--superficie-2);
    color: var(--texto-2); font-size: 12px; }
  .mac:hover { color: var(--texto); }
  .accion { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; margin-top: 16px; }
  .probar { display: flex; gap: 10px; align-items: flex-start; margin-top: 16px; padding: 12px 14px; border-radius: 14px;
    background: var(--superficie-2); color: var(--texto-2); }
  .probar :global(svg) { flex: none; margin-top: 2px; color: var(--acento); }
  .probar :global(.en-linea) { display: inline; margin: 0 2px; vertical-align: -1px; color: var(--texto); }
  .mini { display: grid; place-items: center; width: 32px; height: 32px; border: 0; border-radius: 10px; background: none; color: var(--texto-3); }
  .mini:hover { background: var(--superficie-2); color: var(--texto); }
  .pasos { margin: 0 0 16px; padding-left: 20px; display: flex; flex-direction: column; gap: 10px; line-height: 1.5; color: var(--texto-2); }
  .pasos strong { color: var(--texto); }
  kbd { font: 600 12px var(--mono); padding: 1px 6px; border-radius: 6px; background: var(--superficie-3); border: 1px solid var(--borde-2); }
  .marcas { width: 100%; border-collapse: collapse; font-size: 13px; margin-bottom: 12px; }
  .marcas th { text-align: left; font-weight: 600; color: var(--texto-3); padding: 6px 8px; border-bottom: 1px solid var(--borde); }
  .marcas td { padding: 7px 8px; border-bottom: 1px solid var(--borde); color: var(--texto-2); }
  .marcas td:first-child { color: var(--texto); font-weight: 560; white-space: nowrap; }
  :global(.gira) { animation: girar 1s linear infinite; }
  @keyframes girar { to { transform: rotate(360deg); } }
</style>
