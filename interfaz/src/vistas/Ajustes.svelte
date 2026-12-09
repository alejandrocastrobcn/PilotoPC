<script lang="ts">
  import { ChevronRight, ChevronDown, ArrowLeft, Stethoscope, Info, Smartphone } from '@lucide/svelte';
  import { conexion } from '../lib/api';
  import AjustesApp from './ajustes/AjustesApp.svelte';
  import { tienda } from '../lib/tienda.svelte';
  import { rutas } from '../lib/rutas.svelte';
  import { SECCIONES, CAMPOS } from '../lib/textos';
  import CampoAjuste from './ajustes/CampoAjuste.svelte';
  import ModeloIA from './ajustes/ModeloIA.svelte';
  import Diagnostico from './ajustes/Diagnostico.svelte';
  import Acerca from './ajustes/Acerca.svelte';
  import AjustesVoz from './ajustes/AjustesVoz.svelte';

  const EXTRA = [
    ...(conexion.android
      ? [{ id: 'app', titulo: 'Esta app', icono: Smartphone, descripcion: 'Huella, avisos en el móvil y cambiar de PC.', campos: [] as string[] }]
      : []),
    { id: 'diagnostico', titulo: 'Diagnóstico', icono: Stethoscope, descripcion: 'Revisa que todo funcione y lo arregla.', campos: [] as string[] },
    { id: 'acerca', titulo: 'Acerca de', icono: Info, descripcion: 'Versión, actualizaciones y más.', campos: [] as string[] },
  ];
  const todas = [...SECCIONES, ...EXTRA];
  const elegida = $derived(rutas.sub || null);
  const seccion = $derived(todas.find((s) => s.id === (elegida ?? 'ia')) ?? todas[0]);
  const normales = $derived(seccion.campos.filter((c) => !CAMPOS[c]?.avanzado));
  const avanzados = $derived(seccion.campos.filter((c) => CAMPOS[c]?.avanzado));
  let verAvanzados = $state(false);
  $effect(() => { seccion.id; verAvanzados = false; });
</script>

<div class="ajustes" class:con-seccion={!!elegida}>
  <header class="cabeza-pagina">
    <h1>Ajustes</h1>
    <p class="secundario">Todo se guarda solo al cambiarlo.</p>
  </header>

  <div class="dos">
    <nav class="secciones" aria-label="Secciones de ajustes">
      {#each todas as s, i (s.id)}
        {@const Icono = s.icono}
        {#if i === SECCIONES.length}<hr class="separador" />{/if}
        <a href="#/ajustes/{s.id}" class:activa={seccion.id === s.id} aria-current={seccion.id === s.id ? 'page' : undefined}>
          <span class="icono"><Icono size={17} /></span>
          <span class="texto">
            <span>{s.titulo}</span>
            <span class="desc terciario">{s.descripcion}</span>
          </span>
          <ChevronRight size={16} class="flecha" />
        </a>
      {/each}
    </nav>

    <section class="contenido" aria-labelledby="titulo-seccion">
      <div class="titulo">
        <a class="volver" href="#/ajustes" aria-label="Volver a ajustes"><ArrowLeft size={19} /></a>
        <div>
          <h2 id="titulo-seccion">{seccion.titulo}</h2>
          <p class="secundario pequeno">{seccion.descripcion}</p>
        </div>
      </div>

      {#if !tienda.config && seccion.campos.length}
        <p class="terciario">Cargando…</p>
      {:else}
        {#key seccion.id}
          <div class="panel">
            {#if seccion.id === 'ia'}<ModeloIA /><hr class="separador" />{/if}
            {#if seccion.id === 'diagnostico'}<Diagnostico />{/if}
            {#if seccion.id === 'acerca'}<Acerca />{/if}
            {#if seccion.id === 'app'}<AjustesApp />{/if}
            {#if seccion.id === 'avisos'}<AjustesVoz />{/if}
            {#each normales as id (id)}<CampoAjuste {id} />{/each}
            {#if avanzados.length}
              <button class="avanzadas" onclick={() => (verAvanzados = !verAvanzados)} aria-expanded={verAvanzados}>
                <ChevronDown size={16} style="transform: rotate({verAvanzados ? 0 : -90}deg); transition: transform 160ms" />
                Opciones avanzadas
              </button>
              {#if verAvanzados}
                <div class="lista-avanzada">{#each avanzados as id (id)}<CampoAjuste {id} />{/each}</div>
              {/if}
            {/if}
          </div>
        {/key}
      {/if}
    </section>
  </div>
</div>

<style>
  .ajustes { display: flex; flex-direction: column; gap: 22px; max-width: 1080px; margin: 0 auto; }
  .cabeza-pagina p { margin-top: 6px; }
  .dos { display: grid; grid-template-columns: 280px minmax(0, 1fr); gap: 22px; align-items: start; }
  .secciones { display: flex; flex-direction: column; gap: 2px; position: sticky; top: 0; }
  .secciones a {
    display: flex; align-items: center; gap: 12px; padding: 9px 10px; border-radius: 12px; color: var(--texto-2);
    text-decoration: none; transition: background var(--rapido), color var(--rapido);
  }
  .secciones a:hover { background: var(--superficie); color: var(--texto); }
  .secciones a.activa { background: var(--superficie-2); color: var(--texto); box-shadow: inset 0 0 0 1px var(--borde); }
  .icono {
    flex: none; display: grid; place-items: center; width: 32px; height: 32px; border-radius: 10px; background: var(--superficie-2);
    transition: background var(--rapido), color var(--rapido);
  }
  .activa .icono { background: var(--degradado); color: #071318; }
  .texto { flex: 1; min-width: 0; display: flex; flex-direction: column; font-size: 14.5px; font-weight: 520; }
  .desc { display: none; font-size: 12.5px; font-weight: 400; }
  .secciones :global(.flecha) { display: none; color: var(--texto-3); }
  .separador { margin: 8px 10px; }
  .contenido {
    padding: 22px 54px 22px 26px; border-radius: var(--radio-l); background: var(--superficie); border: 1px solid var(--borde);
    box-shadow: var(--sombra); min-width: 0;
  }
  .titulo { display: flex; align-items: center; gap: 12px; padding-bottom: 8px; }
  .titulo p { margin-top: 3px; }
  .volver { display: none; place-items: center; width: 36px; height: 36px; margin-left: -8px; border-radius: 10px; color: var(--texto); }
  .panel { display: flex; flex-direction: column; animation: aparecer var(--suave) both; }
  .panel > :global(.separador) { margin: 6px 0 4px; }
  .avanzadas {
    display: inline-flex; align-items: center; gap: 6px; align-self: flex-start; margin-top: 12px; padding: 8px 10px 8px 6px;
    border: 0; border-radius: 9px; background: none; color: var(--texto-2); font-size: 14px; font-weight: 520;
  }
  .avanzadas:hover { background: var(--superficie-2); color: var(--texto); }
  .lista-avanzada { display: flex; flex-direction: column; animation: aparecer var(--rapido) both; }

  @media (max-width: 900px) {
    .dos { grid-template-columns: 1fr; }
    .secciones { position: static; padding: 6px; border-radius: var(--radio-l); background: var(--superficie); border: 1px solid var(--borde); }
    .secciones a.activa { background: none; box-shadow: none; }
    .secciones a.activa .icono { background: var(--superficie-2); color: inherit; }
    .desc { display: block; }
    .secciones :global(.flecha) { display: block; }
    .contenido { padding: 18px 18px 20px; }
    .volver { display: grid; }
    .ajustes:not(.con-seccion) .contenido { display: none; }
    .con-seccion .secciones, .con-seccion .cabeza-pagina { display: none; }
  }
</style>
