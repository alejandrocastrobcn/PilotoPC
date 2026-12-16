<script lang="ts">
  // En el móvil: el PC pide ver y manejar este móvil («Pedir al móvil» en la vista Móvil del PC).
  import { ScreenShare } from '@lucide/svelte';
  import { tienda } from '../../lib/tienda.svelte';
  import { espejoMovil } from '../../lib/espejoMovil.svelte';
  import { leerAjustesApp, llamarNativo } from '../../lib/android';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Boton from '../../lib/ui/Boton.svelte';

  const p = $derived(tienda.quien?.tipo === 'movil' ? tienda.pedidoEspejo : null);
  let abierta = $state(false);
  const posible = espejoMovil.posible;
  const hayVersion = $derived(abierta && !posible ? !!leerAjustesApp()?.actualizacion : false);

  $effect(() => {
    if (!p) return;
    espejoMovil.enganchar();
    // ya compartiendo con este PC: no hace falta preguntar
    if (espejoMovil.activo && espejoMovil.estado?.pc === tienda.pc?.id) {
      tienda.pedidoEspejo = null;
      return;
    }
    abierta = true;
  });
  $effect(() => {
    if (abierta && espejoMovil.activo) cerrar();
  });

  function cerrar() {
    abierta = false;
    tienda.pedidoEspejo = null;
  }

  function permitir() {
    espejoMovil.empezar();
    cerrar();
  }
</script>

<Hoja bind:abierta titulo="«{p?.de ?? 'El PC'}» quiere manejar este móvil" ancho={440} alCerrar={cerrar}
  subtitulo={posible ? 'Verá tu pantalla y podrá tocarla y escribir desde el PC.' : undefined}>
  {#if posible}
    <p class="secundario">Si aceptas, Android te preguntará «¿Compartir la pantalla?»: toca <strong>Empezar</strong> (o «Compartir pantalla»). Puedes cortarlo cuando quieras desde la notificación.</p>
  {:else}
    <p class="secundario">Para que el PC pueda manejar este móvil hace falta la app PilotoPC <strong>2.2 o más nueva</strong>.</p>
  {/if}
  {#snippet pie()}
    <Boton variante="fantasma" onclick={cerrar}>Ahora no</Boton>
    {#if posible}
      <Boton variante="primario" icono={ScreenShare} onclick={permitir}>Permitir</Boton>
    {:else if hayVersion}
      <Boton variante="primario" onclick={() => { llamarNativo('actualizar'); cerrar(); }}>Actualizar la app</Boton>
    {/if}
  {/snippet}
</Hoja>
