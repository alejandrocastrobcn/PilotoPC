<script lang="ts">
  import { Smartphone, Settings, Stethoscope, Info, ChevronRight, LogOut, Brain } from '@lucide/svelte';
  import { tienda } from '../lib/tienda.svelte';
  import { conexion } from '../lib/api';
  import Logo from '../lib/Logo.svelte';
  import Punto from '../lib/ui/Punto.svelte';
  import Hoja from '../lib/ui/Hoja.svelte';
  import Boton from '../lib/ui/Boton.svelte';

  const entradas = [
    { href: '#/dispositivos', titulo: 'Dispositivos', texto: 'Vincular, PIN y permisos', icono: Smartphone },
    { href: '#/ajustes/ia', titulo: 'Inteligencia artificial', texto: 'Modelo y velocidad', icono: Brain },
    { href: '#/ajustes', titulo: 'Ajustes', texto: 'Todo lo demás', icono: Settings },
    { href: '#/ajustes/diagnostico', titulo: 'Diagnóstico', texto: 'Revisar y arreglar', icono: Stethoscope },
    { href: '#/ajustes/acerca', titulo: 'Acerca de', texto: 'Versión y actualizaciones', icono: Info },
  ];
  let confirmar = $state(false);
</script>

<div class="mas">
  <div class="pc">
    <Logo tam={44} />
    <div>
      <strong>{tienda.pc?.nombre ?? 'Tu PC'}</strong>
      <span class="secundario pequeno fila-estado">
        <Punto estado={tienda.conectado ? 'ok' : 'aviso'} latido={!tienda.conectado} />
        {tienda.conectado ? 'Conectado' : 'Reconectando…'} · PilotoPC {tienda.version}
      </span>
    </div>
  </div>

  <nav class="lista">
    {#each entradas as e}
      {@const Icono = e.icono}
      <a href={e.href}>
        <span class="icono"><Icono size={18} /></span>
        <span class="texto"><span>{e.titulo}</span><span class="terciario diminuto">{e.texto}</span></span>
        <ChevronRight size={17} class="flecha" />
      </a>
    {/each}
  </nav>

  {#if !tienda.esLocal && !conexion.android}
    <button class="salir" onclick={() => (confirmar = true)}><LogOut size={17} /> Desvincular este {tienda.quien?.tipo === 'movil' ? 'dispositivo' : 'navegador'}</button>
  {/if}
</div>

<Hoja bind:abierta={confirmar} titulo="¿Desvincular este {tienda.quien?.tipo === 'movil' ? 'dispositivo' : 'navegador'}?" ancho={420}
  subtitulo="Para volver a entrar necesitarás un código nuevo del PC.">
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (confirmar = false)}>Cancelar</Boton>
    <Boton variante="peligro" onclick={async () => {
      confirmar = false;
      const id = tienda.quien?.id;
      if (id) await tienda.hacer('DELETE', `/api/dispositivos/${id}`);
      tienda.salirDeEsteDispositivo();
    }}>Desvincular</Boton>
  {/snippet}
</Hoja>

<style>
  .mas { display: flex; flex-direction: column; gap: 18px; max-width: 560px; margin: 0 auto; }
  .pc {
    display: flex; align-items: center; gap: 14px; padding: 18px; border-radius: var(--radio-l);
    background: radial-gradient(120% 140% at 0% 0%, rgba(34, 211, 238, 0.1), transparent 60%), var(--superficie);
    border: 1px solid var(--borde);
  }
  .pc > div { display: flex; flex-direction: column; gap: 3px; }
  .pc strong { font-size: 17px; }
  .fila-estado { display: flex; align-items: center; gap: 7px; }
  .lista { display: flex; flex-direction: column; padding: 6px; border-radius: var(--radio-l); background: var(--superficie); border: 1px solid var(--borde); }
  .lista a { display: flex; align-items: center; gap: 13px; padding: 11px 10px; border-radius: 12px; color: var(--texto); text-decoration: none; }
  .lista a:active { background: var(--superficie-2); }
  .icono { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 11px; background: var(--superficie-2); color: var(--acento); }
  .texto { flex: 1; display: flex; flex-direction: column; font-weight: 520; }
  .lista :global(.flecha) { color: var(--texto-3); }
  .salir {
    display: flex; align-items: center; justify-content: center; gap: 8px; height: 48px; border-radius: 14px;
    border: 1px solid rgba(248, 113, 113, 0.22); background: var(--error-suave); color: var(--error); font-weight: 560;
  }
</style>
