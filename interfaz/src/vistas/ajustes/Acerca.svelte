<script lang="ts">
  import { RefreshCw, Power, Smartphone, Code, CircleCheck, TriangleExclamationPoint, ArrowDownToLine } from '@lucide/svelte';
  import { tienda } from '../../lib/tienda.svelte';
  import { post } from '../../lib/api';
  import { haceCuanto } from '../../lib/formato';
  import Boton from '../../lib/ui/Boton.svelte';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Logo from '../../lib/Logo.svelte';

  const s = $derived(tienda.sistema);
  const a = $derived(tienda.actualizacion);
  const repo = $derived(tienda.config?.valores?.actualizaciones?.repo || 'alejandrocastrobcn/PilotoPC');
  let buscando = $state(false);
  let confirmarSalir = $state(false);

  async function buscar() {
    buscando = true;
    try {
      await post('/api/actualizar');
    } catch (e) {
      tienda.avisar('aviso', (e as Error).message);
    }
    setTimeout(() => (buscando = false), 1200);
  }
  async function salir() {
    confirmarSalir = false;
    await tienda.hacer('POST', '/api/app/salir', {});
  }
</script>

<div class="acerca">
  <div class="marca">
    <Logo tam={56} />
    <div>
      <h2>PilotoPC <span class="degradado-texto">{tienda.version}</span></h2>
      <p class="secundario pequeno">Tu PC, manejado por una IA que vive en tu propia gráfica.</p>
    </div>
  </div>

  <div class="bloque">
    <div class="fila-act">
      {#if a?.buscando || buscando}
        <RefreshCw size={17} class="gira" /><span>Buscando versiones nuevas…</span>
      {:else if a?.nueva}
        <ArrowDownToLine size={17} class="acento" /><span>Hay una versión nueva: <strong>{a.nueva}</strong>. Se instala sola en cuanto no haya ninguna tarea.</span>
      {:else if a?.error}
        <TriangleExclamationPoint size={17} class="aviso" /><span>No pude mirar si hay versión nueva: {a.error}</span>
      {:else}
        <CircleCheck size={17} class="ok" /><span>Tienes la última versión{a?.ultima ? ` · comprobado ${haceCuanto(a.ultima)}` : ''}.</span>
      {/if}
    </div>
    <Boton tam="s" icono={RefreshCw} cargando={a?.buscando || buscando} onclick={buscar}>Buscar ahora</Boton>
  </div>

  <dl class="datos">
    <dt>Ordenador</dt><dd>{s?.nombre ?? '—'}</dd>
    <dt>Sistema</dt><dd class="mono">{s?.so ?? '—'}</dd>
    <dt>Python</dt><dd class="mono">{s?.python ?? '—'}</dd>
    {#if s?.monitores?.length}<dt>Pantallas</dt><dd>{s.monitores.map((m) => `${m.ancho}×${m.alto}`).join(' · ')}</dd>{/if}
    <dt>Dirección</dt><dd class="mono">{s?.lan?.[0] ?? `puerto ${s?.puerto ?? '—'}`}</dd>
  </dl>

  <div class="enlaces">
    <a href="https://github.com/{repo}/releases/latest" target="_blank" rel="noopener noreferrer" class="enlace">
      <Smartphone size={16} /> App para Android{s?.app_android ? ` · ${s.app_android.versionName}` : ''}
    </a>
    <a href="https://github.com/{repo}" target="_blank" rel="noopener noreferrer" class="enlace"><Code size={16} /> Código en GitHub</a>
  </div>

  {#if tienda.esLocal}
    <div class="salir">
      <div>
        <strong>Cerrar PilotoPC del todo</strong>
        <p class="secundario pequeno">Apaga también la IA y el acceso desde el móvil. Con la X de la ventana solo se esconde junto al reloj.</p>
      </div>
      <Boton variante="peligro-suave" icono={Power} onclick={() => (confirmarSalir = true)}>Cerrar</Boton>
    </div>
  {/if}
</div>

<Hoja bind:abierta={confirmarSalir} titulo="¿Cerrar PilotoPC del todo?" ancho={440}
  subtitulo={tienda.ocupado ? 'Hay una tarea en marcha: se detendrá.' : 'Tus dispositivos no podrán conectarse hasta que lo vuelvas a abrir.'}>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (confirmarSalir = false)}>Cancelar</Boton>
    <Boton variante="peligro" icono={Power} onclick={salir}>Cerrar PilotoPC</Boton>
  {/snippet}
</Hoja>

<style>
  .acerca { display: flex; flex-direction: column; gap: 22px; padding: 6px 0 4px; }
  .marca { display: flex; align-items: center; gap: 16px; }
  .marca h2 { font-size: 22px; }
  .marca p { margin-top: 4px; }
  .bloque {
    display: flex; align-items: center; gap: 14px; padding: 14px 16px; border-radius: var(--radio); background: var(--fondo-2);
    border: 1px solid var(--borde); flex-wrap: wrap;
  }
  .fila-act { flex: 1; min-width: 220px; display: flex; align-items: center; gap: 10px; font-size: 14px; color: var(--texto-2); }
  .fila-act strong { color: var(--texto); }
  .fila-act :global(svg) { flex: none; }
  .fila-act :global(.gira) { animation: girar 1s linear infinite; color: var(--acento); }
  .fila-act :global(.acento) { color: var(--acento); }
  .fila-act :global(.ok) { color: var(--ok); }
  .fila-act :global(.aviso) { color: var(--aviso); }
  .datos { display: grid; grid-template-columns: 120px 1fr; gap: 10px 16px; margin: 0; font-size: 14px; }
  .datos dt { color: var(--texto-3); }
  .datos dd { margin: 0; overflow-wrap: anywhere; }
  .datos .mono { font-size: 12.5px; }
  .enlaces { display: flex; gap: 8px; flex-wrap: wrap; }
  .enlace {
    display: inline-flex; align-items: center; gap: 8px; padding: 9px 14px; border-radius: 12px; border: 1px solid var(--borde-2);
    color: var(--texto); font-size: 14px; transition: border-color var(--rapido), background var(--rapido);
  }
  .enlace:hover { text-decoration: none; background: var(--superficie-2); border-color: rgba(34, 211, 238, 0.35); }
  .salir {
    display: flex; align-items: center; gap: 16px; padding: 16px; border-radius: var(--radio);
    border: 1px solid rgba(248, 113, 113, 0.2); background: linear-gradient(90deg, rgba(248, 113, 113, 0.06), transparent);
  }
  .salir > div { flex: 1; }
  .salir p { margin-top: 3px; }
  @media (max-width: 560px) { .salir { flex-direction: column; align-items: stretch; } .datos { grid-template-columns: 96px 1fr; } }
</style>
