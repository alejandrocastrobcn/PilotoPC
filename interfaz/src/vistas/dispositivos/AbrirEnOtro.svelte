<script lang="ts">
  // Abrir PilotoPC en el navegador de otro ordenador escaneando el QR de su lanzador (como WhatsApp Web).
  import { Laptop, ScanQrCode, CircleCheck, CameraOff, KeyRound } from '@lucide/svelte';
  import { onDestroy, tick } from 'svelte';
  import { post } from '../../lib/api';
  import { tienda } from '../../lib/tienda.svelte';
  import { EscanerWeb, escanearNativo, hayEscanerNativo, hayEscanerWeb, leerQrLanzador } from '../../lib/escaner';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Boton from '../../lib/ui/Boton.svelte';

  let { abierta = $bindable(false) }: { abierta?: boolean } = $props();

  type Paso = 'camara' | 'sin_camara' | 'confirmar' | 'enviando' | 'hecho';
  let paso = $state<Paso>('camara');
  let qr = $state('');
  let nombre = $state('');
  let error = $state<string | null>(null);
  let pegado = $state('');
  let video: HTMLVideoElement | undefined = $state();
  let escaner: EscanerWeb | null = null;
  const lanzador = $derived(tienda.sistema?.tunel?.lanzador?.replace(/^https?:\/\//, '').replace(/\/$/, '') ?? '');

  function leido(texto: string) {
    const d = leerQrLanzador(texto.trim());
    if (!d) {
      error = 'Ese QR no es el del lanzador de PilotoPC.';
      return false;
    }
    qr = texto.trim();
    nombre = d.nombre;
    error = null;
    paso = 'confirmar';
    return true;
  }

  async function empezar() {
    paso = 'camara';
    error = null;
    qr = '';
    if (hayEscanerNativo()) {
      const t = await escanearNativo();
      if (!abierta) return;
      if (t) leido(t);
      else abierta = false;
      return;
    }
    if (!(await hayEscanerWeb())) {
      paso = 'sin_camara';
      return;
    }
    await tick();
    if (!video || !abierta) return;
    escaner = new EscanerWeb(video);
    try {
      await escaner.iniciar((t) => !!leerQrLanzador(t), leido);
    } catch (e) {
      paso = 'sin_camara';
      error = (e as Error).name === 'NotAllowedError' ? 'Sin permiso para usar la cámara.' : 'No pude abrir la cámara.';
    }
  }

  function parar() {
    escaner?.detener();
    escaner = null;
  }

  async function abrir() {
    paso = 'enviando';
    error = null;
    try {
      await post('/api/lanzador', { qr });
      paso = 'hecho';
    } catch (e) {
      error = (e as Error).message;
      paso = 'confirmar';
    }
  }

  $effect(() => {
    if (abierta) empezar();
    else parar();
  });
  onDestroy(parar);
</script>

<Hoja bind:abierta titulo="Abrir en otro ordenador" ancho={460} alCerrar={parar}>
  <div class="abrir">
    {#if paso === 'camara'}
      <ol class="pasos secundario">
        <li>En el otro ordenador abre <strong class="mono">{lanzador || 'el lanzador de PilotoPC'}</strong>.</li>
        <li>Apunta la cámara a su código QR.</li>
      </ol>
      <div class="visor">
        <!-- svelte-ignore a11y_media_has_caption -->
        <video bind:this={video} playsinline muted></video>
        <span class="marco"><i></i><i></i><i></i><i></i></span>
        <span class="barrido"></span>
      </div>
      {#if error}<p class="error centro">{error}</p>{/if}

    {:else if paso === 'sin_camara'}
      <div class="vacio">
        <span class="icono aviso"><CameraOff size={22} /></span>
        <p class="secundario">{error ?? 'Este navegador no puede leer códigos QR.'} Con la app <strong>PilotoPC</strong> del móvil se lee al momento.</p>
      </div>
      <label class="pegar">
        <span class="terciario diminuto">O pega aquí el enlace que empieza por <span class="mono">pilotopc://lanzador#</span></span>
        <textarea rows="3" bind:value={pegado} spellcheck="false" autocapitalize="off"></textarea>
      </label>
      <Boton variante="primario" ancho deshabilitado={!pegado.trim()} onclick={() => leido(pegado)}>Continuar</Boton>
      {#if error && pegado}<p class="error centro">{error}</p>{/if}

    {:else if paso === 'confirmar' || paso === 'enviando'}
      <div class="vacio">
        <span class="icono"><Laptop size={24} /></span>
        <h3>¿Abrir PilotoPC en «{nombre}»?</h3>
        <p class="secundario">Ese ordenador podrá ver y usar este PC. Por seguridad, te pedirá además el <strong>PIN</strong>.</p>
      </div>
      {#if error}<p class="error centro">{error}</p>{/if}
      <div class="botones">
        <Boton variante="fantasma" onclick={() => (abierta = false)}>Cancelar</Boton>
        <Boton variante="primario" icono={ScanQrCode} cargando={paso === 'enviando'} onclick={abrir}>Abrir</Boton>
      </div>

    {:else}
      <div class="vacio">
        <span class="icono ok"><CircleCheck size={24} /></span>
        <h3>¡Listo!</h3>
        <p class="secundario">Mira el otro ordenador: entra solo en unos segundos.</p>
        <p class="pin terciario"><KeyRound size={14} /> Tendrás que escribir allí el PIN del PC.</p>
      </div>
      <Boton ancho onclick={() => (abierta = false)}>Cerrar</Boton>
    {/if}
  </div>
</Hoja>

<style>
  .abrir { display: flex; flex-direction: column; gap: 16px; }
  .pasos { margin: 0; padding-left: 20px; font-size: 14px; line-height: 1.7; }
  .pasos strong { color: var(--texto); font-weight: 560; overflow-wrap: anywhere; }
  .visor {
    position: relative; align-self: center; width: min(320px, 100%); aspect-ratio: 1; border-radius: 22px; overflow: hidden;
    background: #000; box-shadow: 0 0 0 1px var(--borde-2), 0 0 50px -12px rgba(34, 211, 238, 0.35);
  }
  .visor video { width: 100%; height: 100%; object-fit: cover; }
  .marco { position: absolute; inset: 16%; }
  .marco i { position: absolute; width: 26px; height: 26px; border: 3px solid var(--acento); filter: drop-shadow(0 0 6px rgba(34, 211, 238, 0.8)); }
  .marco i:nth-child(1) { top: 0; left: 0; border-right: 0; border-bottom: 0; border-top-left-radius: 10px; }
  .marco i:nth-child(2) { top: 0; right: 0; border-left: 0; border-bottom: 0; border-top-right-radius: 10px; }
  .marco i:nth-child(3) { bottom: 0; left: 0; border-right: 0; border-top: 0; border-bottom-left-radius: 10px; }
  .marco i:nth-child(4) { bottom: 0; right: 0; border-left: 0; border-top: 0; border-bottom-right-radius: 10px; }
  .barrido {
    position: absolute; left: 16%; right: 16%; height: 2px; top: 16%; background: var(--acento);
    box-shadow: 0 0 14px 2px rgba(34, 211, 238, 0.7); animation: barrer 2.2s ease-in-out infinite alternate;
  }
  @keyframes barrer { to { top: 84%; } }
  .vacio { display: flex; flex-direction: column; align-items: center; gap: 10px; text-align: center; padding: 6px 0; }
  .vacio h3 { font-size: 18px; }
  .vacio p { font-size: 14px; line-height: 1.5; max-width: 340px; }
  .vacio strong { color: var(--texto); }
  .icono { display: grid; place-items: center; width: 52px; height: 52px; border-radius: 16px; background: var(--acento-suave); color: var(--acento); }
  .icono.ok { background: var(--ok-suave, rgba(52, 211, 153, 0.14)); color: var(--ok); }
  .icono.aviso { background: var(--aviso-suave); color: var(--aviso); }
  .pin { display: inline-flex; align-items: center; gap: 6px; font-size: 13px !important; }
  .pegar { display: flex; flex-direction: column; gap: 6px; }
  .pegar textarea {
    width: 100%; resize: none; padding: 10px 12px; border-radius: 12px; border: 1px solid var(--borde-2); background: var(--fondo-2);
    font: 13px var(--mono, monospace); color: var(--texto);
  }
  .pegar textarea:focus { border-color: var(--acento); box-shadow: var(--anillo); outline: none; }
  .botones { display: flex; gap: 10px; justify-content: flex-end; }
  .error { color: var(--error); font-size: 13.5px; }
  .centro { text-align: center; }
</style>
