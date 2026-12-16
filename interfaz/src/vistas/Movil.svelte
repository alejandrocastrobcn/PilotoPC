<script lang="ts">
  import { onMount } from 'svelte';
  import { Smartphone, TabletSmartphone, ScreenShare, Hand, ChevronRight, MousePointerClick, Keyboard, Settings } from '@lucide/svelte';
  import { tienda, type MovilEspejo } from '../lib/tienda.svelte';
  import { rutas } from '../lib/rutas.svelte';
  import { haceCuanto } from '../lib/formato';
  import Tarjeta from '../lib/ui/Tarjeta.svelte';
  import Boton from '../lib/ui/Boton.svelte';
  import Punto from '../lib/ui/Punto.svelte';
  import Vacio from '../lib/ui/Vacio.svelte';
  import VerMovil from './movil/VerMovil.svelte';

  const remoto = $derived(!!tienda.sistema?.remoto);
  const abierto = $derived(rutas.sub ? tienda.moviles.find((m) => m.id === rutas.sub) ?? null : null);
  let cargado = $state(false);

  onMount(() => {
    tienda.cargarMoviles().catch(() => {}).finally(() => (cargado = true));
  });

  function estadoDe(m: MovilEspejo): { punto: 'ok' | 'aviso' | 'apagado' | 'activo'; texto: string } {
    if (m.compartiendo) return { punto: 'ok', texto: m.viendo ? 'Compartiendo · abierto en otra ventana' : 'Compartiendo su pantalla' };
    if (m.abierta) return { punto: 'activo', texto: 'App abierta' };
    return { punto: 'apagado', texto: `App cerrada · visto ${haceCuanto(m.ultimo_uso)}` };
  }
</script>

{#if rutas.sub}
  {#key rutas.sub}<VerMovil id={rutas.sub} movil={abierto} />{/key}
{:else}
  <div class="pagina">
    <header>
      <h1>Manejar el móvil</h1>
      <p class="secundario">Ve la pantalla de tu móvil aquí y úsalo con el ratón y el teclado del PC.</p>
    </header>

    {#if !remoto && cargado}
      <Tarjeta>
        <div class="apagado">
          <p>El acceso desde el móvil está apagado: el móvil no puede conectarse a este PC.</p>
          <Boton variante="primario" tam="s" icono={Settings} onclick={() => rutas.ir('dispositivos')}>Encenderlo en Dispositivos</Boton>
        </div>
      </Tarjeta>
    {/if}

    {#if cargado && !tienda.moviles.length}
      <Tarjeta>
        <Vacio icono={Smartphone} titulo="No hay ningún móvil vinculado"
          texto="Vincula tu móvil con la app PilotoPC (Dispositivos › Vincular un móvil) y aparecerá aquí.">
          <Boton variante="primario" onclick={() => rutas.ir('dispositivos')}>Ir a Dispositivos</Boton>
        </Vacio>
      </Tarjeta>
    {:else}
      <div class="moviles">
        {#each tienda.moviles as m (m.id)}
          {@const e = estadoDe(m)}
          <button class="movil" class:vivo={m.compartiendo} onclick={() => rutas.ir('movil/' + m.id)}>
            <span class="icono"><TabletSmartphone size={24} /></span>
            <span class="texto">
              <strong>{m.nombre}</strong>
              <span class="terciario pequeno">{m.modelo || 'Móvil'}{m.compartiendo && m.android ? ` · Android ${m.android}` : ''}</span>
              <span class="estado pequeno"><Punto estado={e.punto} latido={m.compartiendo} /> {e.texto}</span>
            </span>
            <span class="ir">
              {m.compartiendo ? 'Manejar' : 'Conectar'}
              <ChevronRight size={17} />
            </span>
          </button>
        {/each}
      </div>
    {/if}

    <Tarjeta titulo="Cómo funciona">
      <ol class="pasos">
        <li>
          <span class="n">1</span>
          <div><strong>Elige tu móvil</strong><p class="secundario pequeno">Le llega un aviso: tócalo (o abre la app PilotoPC, versión 2.2 o más nueva).</p></div>
        </li>
        <li>
          <span class="n">2</span>
          <div><strong>Acepta «Compartir pantalla» en el móvil</strong><p class="secundario pequeno">Android lo pregunta cada vez, por seguridad. Puedes dejar de compartir cuando quieras desde la notificación.</p></div>
        </li>
        <li>
          <span class="n">3</span>
          <div><strong>Solo la primera vez: permite tocar</strong><p class="secundario pequeno">En el móvil, Ajustes › Accesibilidad › «PilotoPC · manejar desde el PC» › Activar. Sin esto solo se puede mirar (y subir o bajar el volumen).</p></div>
        </li>
      </ol>
      <div class="trucos">
        <span><MousePointerClick size={15} /> Clic = tocar · arrastrar = deslizar · clic derecho = atrás · rueda = desplazar · Ctrl + rueda = zoom</span>
        <span><Keyboard size={15} /> Lo que escribes en el teclado del PC aparece en el campo que esté tocado en el móvil. Ctrl+V pega lo que tengas copiado en el PC.</span>
        <span><Hand size={15} /> Funciona por tu WiFi y también desde fuera de casa (por el acceso desde cualquier red).</span>
      </div>
    </Tarjeta>
  </div>
{/if}

<style>
  .pagina { display: flex; flex-direction: column; gap: 20px; max-width: 900px; margin: 0 auto; }
  header { display: flex; flex-direction: column; gap: 6px; }
  .apagado { display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap; }
  .apagado p { margin: 0; }
  .moviles { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 12px; }
  .movil {
    display: flex; align-items: center; gap: 14px; padding: 16px; border-radius: var(--radio-l); text-align: left;
    background: var(--superficie); border: 1px solid var(--borde); color: var(--texto); font: inherit;
    transition: border-color var(--rapido), background var(--rapido), transform var(--rapido);
  }
  .movil:hover { border-color: var(--borde-2); background: var(--superficie-2); }
  .movil:active { transform: scale(0.99); }
  .movil.vivo { border-color: rgba(52, 211, 153, 0.35); background: radial-gradient(120% 140% at 0% 0%, rgba(52, 211, 153, 0.08), transparent 60%), var(--superficie); }
  .icono { flex: none; display: grid; place-items: center; width: 48px; height: 48px; border-radius: 14px; background: var(--superficie-2); color: var(--acento); }
  .vivo .icono { color: var(--ok); }
  .texto { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
  .texto strong { font-size: 15.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .estado { display: flex; align-items: center; gap: 7px; color: var(--texto-2); }
  .ir { flex: none; display: flex; align-items: center; gap: 4px; font-size: 13.5px; font-weight: 580; color: var(--acento); }
  .vivo .ir { color: var(--ok); }
  .pasos { list-style: none; margin: 14px 0 0; padding: 0; display: flex; flex-direction: column; gap: 14px; }
  .pasos li { display: flex; gap: 12px; }
  .pasos .n { flex: none; display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%; background: var(--acento-suave); color: var(--acento); font-weight: 700; font-size: 13px; }
  .pasos p { margin: 3px 0 0; }
  .trucos { margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--borde); display: flex; flex-direction: column; gap: 9px; font-size: 13px; color: var(--texto-2); }
  .trucos span { display: flex; gap: 9px; align-items: flex-start; }
  .trucos :global(svg) { flex: none; margin-top: 2px; color: var(--acento); }
  @media (max-width: 760px) {
    .moviles { grid-template-columns: 1fr; }
  }
</style>
