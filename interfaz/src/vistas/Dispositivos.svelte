<script lang="ts">
  import { Smartphone, Laptop, QrCode, KeyRound, Eye, EyeOff, RefreshCw, Pencil, Unplug, Wifi, Globe, Copy, Settings } from '@lucide/svelte';
  import { tienda, type Dispositivo } from '../lib/tienda.svelte';
  import { post, patch } from '../lib/api';
  import { haceCuanto } from '../lib/formato';
  import Boton from '../lib/ui/Boton.svelte';
  import Interruptor from '../lib/ui/Interruptor.svelte';
  import Hoja from '../lib/ui/Hoja.svelte';
  import Campo from '../lib/ui/Campo.svelte';
  import Punto from '../lib/ui/Punto.svelte';
  import Tarjeta from '../lib/ui/Tarjeta.svelte';

  const remoto = $derived(!!tienda.sistema?.remoto);
  const tunel = $derived(tienda.sistema?.tunel);
  const pin = $derived(tienda.config?.pin ?? null);
  const yo = $derived(tienda.quien?.id);
  const puedeVincular = $derived(tienda.quien?.tipo !== 'navegador');

  // ---- acceso remoto ----
  let cambiando = $state(false);
  let confirmarApagar = $state(false);
  async function ponerRemoto(v: boolean) {
    if (!v && !tienda.esLocal) {
      confirmarApagar = true;
      return;
    }
    cambiando = true;
    const e = await tienda.cambiarAjuste('remoto', 'activo', v);
    if (e) tienda.avisar('error', 'No se pudo cambiar', e);
    await tienda.cargarSistema().catch(() => {});
    cambiando = false;
  }

  // ---- vincular ----
  interface Codigo { caduca: number; corto: string; svg: string; texto: string; datos: { lan: string[]; url?: string } }
  let hoja = $state(false);
  let tipo = $state<'movil' | 'navegador'>('movil');
  let codigo = $state<Codigo | null>(null);
  let pidiendo = $state(false);
  let errorCodigo = $state<string | null>(null);
  let cuantosAlAbrir = 0;
  const restante = $derived(codigo ? Math.max(0, Math.round(codigo.caduca - (tienda.ahora + tienda.desfase))) : 0);

  async function vincular(t: 'movil' | 'navegador') {
    tipo = t;
    hoja = true;
    cuantosAlAbrir = tienda.dispositivos.length;
    await pedirCodigo();
  }
  async function pedirCodigo() {
    pidiendo = true;
    errorCodigo = null;
    try {
      codigo = await post<Codigo>('/api/dispositivos/codigo', { tipo });
    } catch (e) {
      errorCodigo = (e as Error).message;
      codigo = null;
    } finally {
      pidiendo = false;
    }
  }
  // código caducado → otro nuevo solo (mientras la hoja siga abierta)
  $effect(() => { if (hoja && codigo && restante === 0 && !pidiendo) pedirCodigo(); });
  // alguien se ha vinculado → cerrar
  $effect(() => {
    if (hoja && tienda.dispositivos.length > cuantosAlAbrir) {
      hoja = false;
      codigo = null;
    }
  });

  const direcciones = $derived([...(tunel?.activo && tunel.url ? [tunel.url] : []), ...(tienda.sistema?.lan ?? [])]);

  async function copiar(t: string) {
    try {
      await navigator.clipboard.writeText(t);
      tienda.avisar('ok', 'Copiado');
    } catch { /* sin portapapeles */ }
  }

  // ---- PIN ----
  let verPin = $state(false);
  let cambiandoPin = $state(false);
  async function nuevoPin() {
    cambiandoPin = true;
    const r = await tienda.hacer<{ pin: string }>('POST', '/api/pin/nuevo', {}, 'PIN cambiado');
    if (r && tienda.config) tienda.config.pin = r.pin;
    verPin = true;
    cambiandoPin = false;
  }

  // ---- lista ----
  let editando = $state<string | null>(null);
  let nombreNuevo = $state('');
  async function renombrar(d: Dispositivo) {
    const n = nombreNuevo.trim();
    editando = null;
    if (!n || n === d.nombre) return;
    try {
      const r = await patch<{ dispositivos: Dispositivo[] }>(`/api/dispositivos/${d.id}`, { nombre: n });
      tienda.dispositivos = r.dispositivos;
    } catch (e) {
      tienda.avisar('error', (e as Error).message);
    }
  }
  let aQuitar = $state<Dispositivo | null>(null);
  let hojaQuitar = $state(false);
  async function quitar() {
    if (!aQuitar) return;
    const esYo = aQuitar.id === yo;
    const r = await tienda.hacer<{ dispositivos: Dispositivo[] }>('DELETE', `/api/dispositivos/${aQuitar.id}`, undefined, 'Desvinculado');
    if (r) tienda.dispositivos = r.dispositivos;
    hojaQuitar = false;
    if (esYo) tienda.salirDeEsteDispositivo();
  }
</script>

<div class="pagina">
  <header>
    <h1>Dispositivos</h1>
    <p class="secundario">Controla este PC desde tu móvil o desde el navegador de otro ordenador.</p>
  </header>

  <Tarjeta destacada={remoto}>
    <div class="acceso">
      <div class="icono-grande" class:encendido={remoto}><Smartphone size={26} /></div>
      <div class="texto">
        <h2>Acceso desde el móvil</h2>
        <p class="secundario pequeno">
          {#if !remoto}
            Apagado. Nadie puede conectarse a este PC desde fuera.
          {:else if tunel?.activo}
            Encendido · desde tu WiFi y desde cualquier otra red (datos, otra WiFi…).
          {:else}
            Encendido · desde los dispositivos de tu misma WiFi.
          {/if}
        </p>
      </div>
      {#if tienda.esLocal}
        <Interruptor activo={remoto} deshabilitado={cambiando} alCambiar={ponerRemoto} nombre="Acceso desde el móvil" />
      {:else}
        <Boton variante="peligro-suave" tam="s" onclick={() => ponerRemoto(false)}>Apagar</Boton>
      {/if}
    </div>

    {#if remoto}
      <div class="conexiones">
        <div class="via">
          <Wifi size={16} />
          <span>Misma WiFi</span>
          <span class="valor mono">{tienda.sistema?.lan?.[0]?.replace(/^https?:\/\//, '') ?? '—'}</span>
          <Punto estado={tienda.sistema?.lan?.length ? 'ok' : 'aviso'} />
        </div>
        {#if tunel}
          <div class="via">
            <Globe size={16} />
            <span>Cualquier red</span>
            <span class="valor">{tunel.activo ? 'Disponible' : tunel.estado}</span>
            <Punto estado={tunel.activo ? 'ok' : tunel.error ? 'error' : 'aviso'} latido={!tunel.activo && !tunel.error} />
          </div>
        {/if}
      </div>
      {#if puedeVincular}
        <div class="vincular">
          <Boton variante="primario" icono={QrCode} onclick={() => vincular('movil')}>Vincular un móvil</Boton>
          <Boton icono={Laptop} onclick={() => vincular('navegador')}>Vincular un navegador</Boton>
        </div>
      {/if}
    {/if}
  </Tarjeta>

  {#if tienda.esLocal && remoto}
    <Tarjeta titulo="PIN para navegadores" subtitulo="Lo pide el navegador de otro PC una vez al día, además del código de vinculación.">
      {#snippet acciones()}
        <Boton tam="s" variante="fantasma" icono={RefreshCw} cargando={cambiandoPin} onclick={nuevoPin}>Cambiar</Boton>
      {/snippet}
      <div class="pin">
        <KeyRound size={18} />
        <span class="cifras mono numeros">{pin ? (verPin ? pin.replace(/(\d{3})(\d{3})/, '$1 $2') : '••• •••') : '—'}</span>
        <button class="ojo" onclick={() => (verPin = !verPin)} aria-label={verPin ? 'Ocultar PIN' : 'Ver PIN'}>
          {#if verPin}<EyeOff size={17} />{:else}<Eye size={17} />{/if}
        </button>
      </div>
    </Tarjeta>
  {/if}

  <Tarjeta titulo="Vinculados" subtitulo={tienda.dispositivos.length ? `${tienda.dispositivos.length} dispositivo${tienda.dispositivos.length === 1 ? '' : 's'}` : undefined}>
    {#snippet acciones()}
      <a href="#/ajustes/movil" class="ajustes-enlace"><Settings size={14} /> Permisos</a>
    {/snippet}
    {#if tienda.dispositivos.length}
      <ul class="lista">
        {#each tienda.dispositivos as d (d.id)}
          <li>
            <span class="icono-disp">{#if d.tipo === 'movil'}<Smartphone size={18} />{:else}<Laptop size={18} />{/if}</span>
            <div class="info">
              {#if editando === d.id}
                <!-- svelte-ignore a11y_autofocus -->
                <input class="renombrar" bind:value={nombreNuevo} autofocus maxlength="60"
                  onblur={() => renombrar(d)} onkeydown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); if (e.key === 'Escape') editando = null; }} />
              {:else}
                <strong>{d.nombre}{#if d.id === yo}<span class="yo">Este</span>{/if}</strong>
              {/if}
              <span class="terciario diminuto">
                {d.tipo === 'movil' ? 'Móvil' : 'Navegador'}{d.modelo && d.tipo === 'movil' ? ` · ${d.modelo}` : ''} · usado {haceCuanto(d.ultimo_uso)}
              </span>
            </div>
            <div class="botones">
              <button onclick={() => { editando = d.id; nombreNuevo = d.nombre; }} aria-label="Renombrar {d.nombre}" title="Renombrar"><Pencil size={15} /></button>
              <button class="peligro" onclick={() => { aQuitar = d; hojaQuitar = true; }} aria-label="Desvincular {d.nombre}" title="Desvincular"><Unplug size={15} /></button>
            </div>
          </li>
        {/each}
      </ul>
    {:else}
      <p class="terciario pequeno">Aún no has vinculado ninguno.{remoto ? '' : ' Enciende el acceso desde el móvil para empezar.'}</p>
    {/if}
  </Tarjeta>
</div>

<Hoja bind:abierta={hoja} titulo={tipo === 'movil' ? 'Vincular un móvil' : 'Vincular un navegador'} ancho={480}
  alCerrar={() => (codigo = null)}>
  <div class="vinculacion">
    {#if tipo === 'movil'}
      <ol class="pasos secundario">
        <li>Abre la app <strong>PilotoPC</strong> en el móvil.</li>
        <li>Toca <strong>Escanear QR</strong> y apunta aquí.</li>
      </ol>
      <div class="qr" class:apagado={pidiendo || !codigo}>
        {#if codigo?.svg}{@html codigo.svg}{:else if errorCodigo}<p class="error">{errorCodigo}</p>{/if}
      </div>
      {#if codigo}<p class="centro terciario pequeno">¿Sin cámara? Escribe el código: <span class="mono corto-mini">{codigo.corto}</span></p>{/if}
    {:else}
      <ol class="pasos secundario">
        <li>En el otro ordenador abre {direcciones.length > 1 ? 'una de estas direcciones' : 'esta dirección'}:</li>
      </ol>
      <div class="direcciones">
        {#each direcciones as d}
          <button class="direccion mono" onclick={() => copiar(d)} title="Copiar">{d.replace(/\/$/, '')}<Copy size={13} /></button>
        {/each}
      </div>
      <ol class="pasos secundario" start="2">
        <li>Escribe este código{pin ? ' y después el PIN' : ''}:</li>
      </ol>
      <div class="corto mono" class:apagado={pidiendo || !codigo}>{codigo?.corto ?? '····-····'}</div>
      {#if errorCodigo}<p class="error centro">{errorCodigo}</p>{/if}
    {/if}
    {#if codigo}
      <div class="caduca terciario diminuto">
        <span class="barra"><span style="width: {Math.min(100, (restante / 300) * 100)}%"></span></span>
        Caduca en {Math.floor(restante / 60)}:{String(restante % 60).padStart(2, '0')} · se renueva solo
      </div>
    {/if}
  </div>
</Hoja>

<Hoja bind:abierta={confirmarApagar} titulo="¿Apagar el acceso remoto?" ancho={440}
  subtitulo="Este dispositivo se desconectará y no podrás volver a entrar hasta que lo enciendas desde el PC.">
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (confirmarApagar = false)}>Cancelar</Boton>
    <Boton variante="peligro" onclick={async () => { confirmarApagar = false; await tienda.cambiarAjuste('remoto', 'activo', false); }}>Apagar</Boton>
  {/snippet}
</Hoja>

<Hoja bind:abierta={hojaQuitar} titulo="¿Desvincular «{aQuitar?.nombre}»?" ancho={440}
  subtitulo={aQuitar?.id === yo ? 'Es este mismo dispositivo: tendrás que vincularlo otra vez.' : 'Dejará de poder controlar este PC al momento.'}>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (hojaQuitar = false)}>Cancelar</Boton>
    <Boton variante="peligro" icono={Unplug} onclick={quitar}>Desvincular</Boton>
  {/snippet}
</Hoja>

<style>
  .pagina { display: flex; flex-direction: column; gap: 20px; max-width: 760px; margin: 0 auto; }
  header p { margin-top: 6px; }
  .acceso { display: flex; align-items: center; gap: 16px; }
  .icono-grande {
    flex: none; display: grid; place-items: center; width: 54px; height: 54px; border-radius: 17px; background: var(--superficie-3);
    color: var(--texto-3); transition: all var(--suave);
  }
  .icono-grande.encendido { background: var(--degradado); color: #071318; box-shadow: 0 8px 26px -8px rgba(34, 211, 238, 0.6); }
  .texto { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
  .texto h2 { font-size: 18px; }
  .conexiones { display: flex; flex-direction: column; gap: 2px; margin-top: 18px; padding-top: 12px; border-top: 1px solid var(--borde); }
  .via { display: flex; align-items: center; gap: 10px; padding: 8px 2px; font-size: 14px; color: var(--texto-2); }
  .via .valor { margin-left: auto; color: var(--texto); font-size: 13px; }
  .vincular { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; }

  .pin { display: flex; align-items: center; gap: 14px; color: var(--texto-2); }
  .cifras { font-size: 26px; font-weight: 600; letter-spacing: 0.12em; color: var(--texto); }
  .ojo { display: grid; place-items: center; width: 34px; height: 34px; border: 0; border-radius: 10px; background: none; color: var(--texto-3); }
  .ojo:hover { background: var(--superficie-2); color: var(--texto); }

  .ajustes-enlace { display: inline-flex; align-items: center; gap: 5px; font-size: 13px; color: var(--texto-3); }
  .ajustes-enlace:hover { color: var(--acento); text-decoration: none; }
  .lista { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
  .lista li { display: flex; align-items: center; gap: 12px; padding: 10px 4px; border-radius: 12px; }
  .lista li + li { border-top: 1px solid var(--borde); }
  .icono-disp {
    flex: none; display: grid; place-items: center; width: 40px; height: 40px; border-radius: 12px; background: var(--superficie-2);
    color: var(--acento);
  }
  .info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .info strong { font-weight: 560; display: flex; align-items: center; gap: 8px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .yo { font-size: 11px; font-weight: 600; padding: 1px 7px; border-radius: 99px; background: var(--acento-suave); color: var(--acento); }
  .renombrar {
    height: 32px; padding: 0 10px; border-radius: 9px; border: 1px solid var(--acento); background: var(--fondo-2); font-size: 14px;
    box-shadow: var(--anillo);
  }
  .botones { display: flex; gap: 2px; }
  .botones button {
    display: grid; place-items: center; width: 34px; height: 34px; border: 0; border-radius: 10px; background: none; color: var(--texto-3);
    transition: background var(--rapido), color var(--rapido);
  }
  .botones button:hover { background: var(--superficie-2); color: var(--texto); }
  .botones button.peligro:hover { background: var(--error-suave); color: var(--error); }

  .vinculacion { display: flex; flex-direction: column; gap: 14px; }
  .pasos { margin: 0; padding-left: 20px; font-size: 14px; line-height: 1.7; }
  .pasos strong { color: var(--texto); }
  .qr {
    align-self: center; width: 240px; height: 240px; padding: 14px; border-radius: 20px; background: #fff;
    display: grid; place-items: center; box-shadow: 0 0 0 1px var(--borde-2), 0 0 50px -10px rgba(34, 211, 238, 0.35);
    transition: opacity var(--suave), filter var(--suave);
  }
  .qr :global(svg) { width: 100%; height: 100%; }
  .qr .error { color: #b91c1c; font-size: 13px; text-align: center; }
  .apagado { opacity: 0.25; filter: blur(3px); }
  .corto {
    align-self: center; padding: 16px 26px; border-radius: 18px; font-size: 38px; font-weight: 650; letter-spacing: 0.14em;
    background: var(--fondo-2); border: 1px solid var(--borde-2); box-shadow: 0 0 40px -14px rgba(34, 211, 238, 0.5);
    transition: opacity var(--suave), filter var(--suave);
  }
  .corto-mini { color: var(--texto); letter-spacing: 0.08em; font-weight: 600; }
  .direcciones { display: flex; flex-direction: column; gap: 6px; margin-top: -6px; }
  .direccion {
    display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 14px; border-radius: 12px;
    border: 1px solid var(--borde-2); background: var(--fondo-2); color: var(--acento); font-size: 13.5px; text-align: left;
    overflow-wrap: anywhere;
  }
  .direccion :global(svg) { flex: none; color: var(--texto-3); }
  .direccion:hover { border-color: rgba(34, 211, 238, 0.4); }
  .caduca { display: flex; flex-direction: column; align-items: center; gap: 8px; }
  .caduca .barra { width: 180px; height: 3px; border-radius: 99px; background: var(--superficie-3); overflow: hidden; }
  .caduca .barra span { display: block; height: 100%; background: var(--degradado); transition: width 1s linear; }
  .centro { text-align: center; }
  .error { color: var(--error); font-size: 13.5px; }
  @media (max-width: 560px) { .vincular :global(button) { flex: 1; } }
</style>
