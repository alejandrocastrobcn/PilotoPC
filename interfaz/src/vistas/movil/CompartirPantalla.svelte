<script lang="ts">
  // En la app del móvil: compartir su pantalla con el PC para manejarlo desde allí.
  import { onMount } from 'svelte';
  import { ScreenShare, ScreenShareOff, Hand, CircleCheck, ShieldCheck, Info } from '@lucide/svelte';
  import { espejoMovil } from '../../lib/espejoMovil.svelte';
  import { tienda } from '../../lib/tienda.svelte';
  import Boton from '../../lib/ui/Boton.svelte';
  import Punto from '../../lib/ui/Punto.svelte';

  const e = $derived(espejoMovil.estado);
  const activo = $derived(espejoMovil.activo);
  const otroPc = $derived(activo && e?.pc && tienda.pc?.id && e.pc !== tienda.pc.id ? e.nombre || 'otro PC' : null);
  const texto = $derived(
    !activo ? 'No estás compartiendo la pantalla.'
      : otroPc ? `Compartiendo con «${otroPc}».`
      : e?.fase === 'viendo' ? 'El PC está viendo y manejando este móvil.'
      : e?.fase === 'esperando' ? 'Compartiendo. El PC aún no lo ha abierto (no se gasta batería hasta entonces).'
      : e?.fase === 'reconectando' ? 'Se cortó la conexión: volviendo a conectar…'
      : 'Conectando con el PC…',
  );

  onMount(() => {
    espejoMovil.enganchar();
    const alVolver = () => {
      if (document.visibilityState === 'visible') espejoMovil.enganchar();
    };
    document.addEventListener('visibilitychange', alVolver);
    return () => document.removeEventListener('visibilitychange', alVolver);
  });
</script>

<div class="compartir">
  <div class="estado" class:vivo={activo}>
    <span class="icono">{#if activo}<ScreenShare size={22} />{:else}<ScreenShareOff size={22} />{/if}</span>
    <div>
      <strong><Punto estado={activo ? (e?.fase === 'viendo' ? 'ok' : 'aviso') : 'apagado'} latido={activo && e?.fase !== 'viendo'} /> {activo ? 'Compartiendo' : 'Sin compartir'}</strong>
      <p class="secundario pequeno">{texto}</p>
      {#if e?.detalle && !activo}<p class="detalle pequeno">{e.detalle}</p>{/if}
    </div>
  </div>

  {#if activo}
    <Boton variante="peligro" ancho icono={ScreenShareOff} onclick={() => espejoMovil.parar()}>Dejar de compartir</Boton>
  {:else}
    <Boton variante="primario" ancho icono={ScreenShare} onclick={() => espejoMovil.empezar()}>Compartir la pantalla con {tienda.pc?.nombre ?? 'el PC'}</Boton>
  {/if}

  <div class="toques">
    {#if e?.toques}
      <span class="fila ok"><CircleCheck size={17} /> Tocar desde el PC: activado</span>
    {:else}
      <span class="fila"><Hand size={17} /> <span>Para <strong>tocar y escribir</strong> desde el PC (no solo mirar), activa «PilotoPC · manejar desde el PC» en Accesibilidad. Solo hay que hacerlo una vez.</span></span>
      <Boton variante="secundario" tam="s" onclick={() => espejoMovil.accesibilidad()}>Abrir Accesibilidad</Boton>
      {#if (e?.android ?? 0) >= 33}
        <p class="nota"><Info size={14} /> <span>¿Sale en gris o dice «Ajuste restringido»? Abre la información de la app, toca <strong>⋮</strong> (arriba a la derecha) › <strong>Permitir ajustes restringidos</strong>, y vuelve a probar.</span></p>
        <Boton variante="fantasma" tam="s" onclick={() => espejoMovil.infoApp()}>Abrir información de la app</Boton>
      {/if}
    {/if}
  </div>

  <p class="privado terciario pequeno"><ShieldCheck size={14} /> Solo lo ve tu PC, cifrado. Android te pregunta cada vez y enseña un aviso mientras compartes; puedes cortarlo cuando quieras.</p>
</div>

<style>
  .compartir { display: flex; flex-direction: column; gap: 16px; }
  .estado { display: flex; gap: 13px; align-items: flex-start; padding: 14px; border-radius: var(--radio); background: var(--superficie-2); border: 1px solid var(--borde); }
  .estado.vivo { border-color: rgba(52, 211, 153, 0.3); }
  .icono { flex: none; display: grid; place-items: center; width: 42px; height: 42px; border-radius: 13px; background: var(--superficie-3); color: var(--texto-2); }
  .vivo .icono { background: var(--ok-suave); color: var(--ok); }
  .estado strong { display: flex; align-items: center; gap: 8px; }
  .estado p { margin: 4px 0 0; }
  .detalle { color: var(--aviso); }
  .toques { display: flex; flex-direction: column; align-items: flex-start; gap: 10px; padding-top: 4px; }
  .fila { display: flex; gap: 10px; align-items: flex-start; font-size: 14px; color: var(--texto-2); line-height: 1.45; }
  .fila :global(svg) { flex: none; margin-top: 2px; color: var(--acento); }
  .fila.ok, .fila.ok :global(svg) { color: var(--ok); }
  .nota { display: flex; gap: 8px; margin: 0; font-size: 12.5px; color: var(--texto-3); line-height: 1.45; }
  .nota :global(svg) { flex: none; margin-top: 2px; }
  .privado { display: flex; gap: 8px; align-items: flex-start; margin: 0; line-height: 1.45; }
  .privado :global(svg) { flex: none; margin-top: 2px; }
</style>
