<script lang="ts">
  import { Volume2, Mic, BellRing } from '@lucide/svelte';
  import { tienda } from '../../lib/tienda.svelte';
  import { conexion } from '../../lib/api';
  import { dictadoDisponible, lecturaDisponible, leerAlTerminar, ponerLeerAlTerminar, leerEnVozAlta } from '../../lib/voz.svelte';
  import Interruptor from '../../lib/ui/Interruptor.svelte';
  import Boton from '../../lib/ui/Boton.svelte';

  let leer = $state(leerAlTerminar());
  const dictado = dictadoDisponible() && (conexion.android || window.isSecureContext);
  let permiso = $state(typeof Notification !== 'undefined' ? Notification.permission : 'denied');
  const navegador = !tienda.esLocal && !conexion.android && typeof Notification !== 'undefined';

  async function pedir() {
    permiso = await Notification.requestPermission();
  }
</script>

<div class="bloque">
  <h3>En este dispositivo</h3>
  {#if lecturaDisponible()}
    <div class="fila-voz">
      <Interruptor etiqueta="Leer el resultado en voz alta" ayuda="Al terminar una tarea, lo dice en voz alta (si tienes PilotoPC a la vista)."
        bind:activo={leer} alCambiar={(v) => ponerLeerAlTerminar(v)} />
      <Boton tam="s" variante="fantasma" icono={Volume2} onclick={() => leerEnVozAlta('Hola. Así sonará el resultado de tus tareas.')}>Probar</Boton>
    </div>
  {/if}
  <p class="estado"><Mic size={15} />
    {#if dictado}Dictado disponible: pulsa el micrófono al escribir una tarea o al escribir en el PC.
    {:else if dictadoDisponible()}El dictado necesita conexión segura: entra «Desde cualquier red» (https) o usa el micrófono del teclado.
    {:else}Este navegador no sabe dictar: usa el micrófono del teclado del móvil.{/if}
  </p>
  {#if navegador}
    <p class="estado"><BellRing size={15} />
      {#if permiso === 'granted'}Este navegador te avisará aunque la pestaña esté en segundo plano.
      {:else if permiso === 'denied'}Los avisos de este navegador están bloqueados (cámbialo en el candado de la barra de direcciones).
      {:else}Este navegador aún no puede avisarte en segundo plano. <button class="enlace" onclick={pedir}>Permitir avisos</button>{/if}
    </p>
  {/if}
</div>
<hr class="separador" />

<style>
  .bloque { display: flex; flex-direction: column; gap: 10px; padding: 6px 0 12px; }
  h3 { font-size: 13px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--texto-3); }
  .fila-voz { display: flex; align-items: center; gap: 12px; }
  .fila-voz :global(.interruptor) { flex: 1; }
  .estado { display: flex; align-items: flex-start; gap: 9px; font-size: 13px; color: var(--texto-2); line-height: 1.45; }
  .estado :global(svg) { flex: none; margin-top: 2px; color: var(--acento); }
  .enlace { border: 0; background: none; padding: 0; color: var(--acento); font: inherit; font-weight: 560; }
</style>
