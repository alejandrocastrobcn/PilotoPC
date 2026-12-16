<script lang="ts">
  import { tienda } from './lib/tienda.svelte';
  import { rutas } from './lib/rutas.svelte';
  import Marco from './lib/Marco.svelte';
  import Avisos from './lib/ui/Avisos.svelte';
  import Entrar from './vistas/Entrar.svelte';
  import Inicio from './vistas/Inicio.svelte';
  import Tareas from './vistas/Tareas.svelte';
  import Resultados from './vistas/Resultados.svelte';
  import Dispositivos from './vistas/Dispositivos.svelte';
  import Ajustes from './vistas/Ajustes.svelte';
  import Mas from './vistas/Mas.svelte';
  import Pantalla from './vistas/Pantalla.svelte';
  import Archivos from './vistas/Archivos.svelte';
  import Minecraft from './vistas/Minecraft.svelte';
  import Movil from './vistas/Movil.svelte';
  import PedidoEspejo from './vistas/movil/PedidoEspejo.svelte';
  import CentroAvisos from './vistas/avisos/CentroAvisos.svelte';
  import HojaPortapapeles from './vistas/portapapeles/HojaPortapapeles.svelte';
  import ChipCopiado from './vistas/portapapeles/ChipCopiado.svelte';
  import GuardarGrabacion from './vistas/macros/GuardarGrabacion.svelte';

  const VISTAS = { inicio: Inicio, tareas: Tareas, resultados: Resultados, dispositivos: Dispositivos, ajustes: Ajustes, mas: Mas, pantalla: Pantalla, archivos: Archivos, minecraft: Minecraft, movil: Movil };
  const Vista = $derived(VISTAS[rutas.seccion as keyof typeof VISTAS] ?? Inicio);
  const TITULOS: Record<string, string> = {
    inicio: 'PilotoPC', tareas: 'Tareas · PilotoPC', resultados: 'Resultados · PilotoPC', dispositivos: 'Dispositivos · PilotoPC',
    ajustes: 'Ajustes · PilotoPC', mas: 'PilotoPC', pantalla: 'Pantalla · PilotoPC', archivos: 'Archivos · PilotoPC', minecraft: 'Minecraft · PilotoPC',
    movil: 'Móvil · PilotoPC',
  };

  $effect(() => {
    const ocupado = tienda.ocupado;
    document.title = (ocupado ? '● ' : '') + (TITULOS[rutas.seccion] ?? 'PilotoPC');
  });

  tienda.iniciar();
</script>

{#if tienda.fase === 'lista'}
  <Marco>
    <div class="vista" class:sin-margen={rutas.seccion === 'pantalla' || (rutas.seccion === 'movil' && !!rutas.sub)}>
      {#key rutas.seccion}<Vista />{/key}
    </div>
  </Marco>
  <CentroAvisos />
  <HojaPortapapeles />
  <ChipCopiado />
  <GuardarGrabacion />
  <PedidoEspejo />
{:else}
  <Entrar />
{/if}
<Avisos />

<style>
  .vista { padding: 34px 40px 48px; min-height: 100%; animation: aparecer var(--suave) both; }
  .vista.sin-margen { padding: 0; height: 100%; }
  @media (max-width: 760px) {
    .vista { padding: calc(18px + var(--seguro-arriba)) 16px 28px; }
  }
</style>
