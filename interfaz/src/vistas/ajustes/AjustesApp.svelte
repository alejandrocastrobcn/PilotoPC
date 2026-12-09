<script lang="ts">
  // Ajustes de la app Android (no del PC): huella al abrir, avisos en el móvil, versión y cambiar de PC.
  import { onMount } from 'svelte';
  import { ArrowDownToLine, CircleCheck, Globe, Monitor, Wifi, BellOff } from '@lucide/svelte';
  import { leerAjustesApp, llamarNativo, type AjustesApp } from '../../lib/android';
  import Interruptor from '../../lib/ui/Interruptor.svelte';
  import Boton from '../../lib/ui/Boton.svelte';
  import Logo from '../../lib/Logo.svelte';

  let a = $state<AjustesApp | null>(leerAjustesApp());

  onMount(() => {
    // la app avisa cuando cambia algo (huella confirmada, permiso de avisos…)
    window.__pilotoAjustesApp = (json: string) => {
      try {
        a = JSON.parse(json) as AjustesApp;
      } catch {
        /* nada */
      }
    };
    const alVolver = () => {
      if (document.visibilityState === 'visible') a = leerAjustesApp();
    };
    document.addEventListener('visibilitychange', alVolver);
    return () => {
      window.__pilotoAjustesApp = undefined;
      document.removeEventListener('visibilitychange', alVolver);
    };
  });

  function cambiar(clave: 'huella' | 'avisos', valor: boolean) {
    llamarNativo('cambiarAjusteApp', clave, valor);
    a = leerAjustesApp() ?? a;
  }
</script>

{#if a}
  <div class="cabeza">
    <Logo tam={48} />
    <div>
      <strong>PilotoPC para Android <span class="degradado-texto">{a.version}</span></strong>
      <span class="ruta terciario">
        {#if a.ruta === 'internet'}<Globe size={13} /> Conectado por Internet{:else if a.ruta === 'wifi'}<Wifi size={13} /> Conectado por tu WiFi{/if}
      </span>
    </div>
  </div>

  <div class="bloque">
    <h3>En este móvil</h3>
    <Interruptor etiqueta="Pedir la huella al abrir" activo={a.huella} deshabilitado={!a.huellaPosible && !a.huella}
      ayuda={a.huellaPosible ? 'Nadie con tu móvil desbloqueado podrá entrar en tus PC sin tu huella (o el PIN del móvil).'
        : 'Pon un bloqueo de pantalla en el móvil (huella, PIN o patrón) para poder usarlo.'}
      alCambiar={(v) => cambiar('huella', v)} />
    <Interruptor etiqueta="Avisos del PC en el móvil" activo={a.avisos}
      ayuda="Te avisa cuando termina una tarea o pasa algo en el PC, aunque la app esté cerrada."
      alCambiar={(v) => cambiar('avisos', v)} />
    {#if a.avisos && !a.avisosPermitidos}
      <p class="nota"><BellOff size={15} /> Android tiene bloqueadas las notificaciones de PilotoPC.
        <button class="enlace" onclick={() => cambiar('avisos', true)}>Permitir</button></p>
    {/if}
  </div>
  <hr class="separador" />

  <div class="bloque">
    <h3>Versión</h3>
    {#if a.actualizacion}
      <div class="fila">
        <span class="estado"><ArrowDownToLine size={16} class="acento" /> Hay una versión nueva: <strong>{a.actualizacion.versionName}</strong></span>
        <Boton variante="primario" tam="s" onclick={() => llamarNativo('actualizar')}>Actualizar</Boton>
      </div>
    {:else}
      <span class="estado"><CircleCheck size={16} class="ok" /> Tienes la última versión de la app.</span>
    {/if}
  </div>
  <hr class="separador" />

  <div class="bloque">
    <h3>Tus PC</h3>
    <div class="fila">
      <span class="estado">{a.pcs === 1 ? 'Tienes 1 PC vinculado.' : `Tienes ${a.pcs} PC vinculados.`}</span>
      <Boton tam="s" icono={Monitor} onclick={() => llamarNativo('cambiarPc')}>Cambiar de PC</Boton>
    </div>
  </div>
{:else}
  <p class="terciario">Estos ajustes solo están en la app para Android.</p>
{/if}

<style>
  .cabeza { display: flex; align-items: center; gap: 14px; padding: 6px 0 16px; }
  .cabeza div { display: flex; flex-direction: column; gap: 4px; }
  .cabeza strong { font-size: 16px; }
  .ruta { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; }
  .bloque { display: flex; flex-direction: column; gap: 12px; padding: 8px 0 14px; }
  h3 { font-size: 13px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--texto-3); }
  .fila { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .estado { display: inline-flex; align-items: center; gap: 8px; font-size: 14px; color: var(--texto-2); }
  .estado :global(.acento) { color: var(--acento); }
  .estado :global(.ok) { color: var(--ok); }
  .nota { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 13px; color: var(--aviso); }
  .enlace { border: 0; background: none; padding: 0; color: var(--acento); font: inherit; font-weight: 600; }
</style>
