<script lang="ts">
  import { MonitorSmartphone } from '@lucide/svelte';
  import Vacio from '../lib/ui/Vacio.svelte';
</script>

<div class="pantalla">
  <Vacio icono={MonitorSmartphone} titulo="Pantalla remota" texto="Conectando con la pantalla del PC…" />
</div>

<style>
  .pantalla { display: grid; place-items: center; height: 100%; }
</style>
