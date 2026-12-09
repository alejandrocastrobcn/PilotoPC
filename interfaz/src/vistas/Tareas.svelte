<script lang="ts">
  import { ListTodo, CalendarClock, Clapperboard } from '@lucide/svelte';
  import { rutas } from '../lib/rutas.svelte';
  import { tienda } from '../lib/tienda.svelte';
  import Segmentado from '../lib/ui/Segmentado.svelte';
  import Guardadas from './tareas/Guardadas.svelte';
  import Programadas from './tareas/Programadas.svelte';
  import Macros from './tareas/Macros.svelte';

  type Pestana = 'guardadas' | 'programadas' | 'macros';
  const pestana = $derived<Pestana>(rutas.sub === 'programadas' || rutas.sub === 'macros' ? rutas.sub : 'guardadas');
  const opciones = $derived([
    { valor: 'guardadas' as Pestana, etiqueta: `Guardadas${tienda.tareas.length ? ` · ${tienda.tareas.length}` : ''}`, icono: ListTodo },
    { valor: 'programadas' as Pestana, etiqueta: 'Programadas', icono: CalendarClock },
    { valor: 'macros' as Pestana, etiqueta: 'Macros', icono: Clapperboard },
  ]);
</script>

<div class="pagina">
  <header class="cabeza">
    <h1>Tareas</h1>
    <Segmentado {opciones} valor={pestana} etiqueta="Tipo de tareas"
      alCambiar={(v) => rutas.ir(v === 'guardadas' ? 'tareas' : `tareas/${v}`)} />
  </header>
  {#key pestana}
    {#if pestana === 'programadas'}<Programadas />{:else if pestana === 'macros'}<Macros />{:else}<Guardadas />{/if}
  {/key}
</div>

<style>
  .pagina { display: flex; flex-direction: column; gap: 20px; max-width: 1100px; margin: 0 auto; }
  .cabeza { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
  @media (max-width: 760px) {
    .cabeza :global(.segmentado) { width: 100%; display: grid; }
    .cabeza :global(.segmentado button) { padding: 0 6px; }
  }
</style>
