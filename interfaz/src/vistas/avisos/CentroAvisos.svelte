<script lang="ts">
  import {
    BellOff, ListTodo, ShieldAlert, CalendarClock, FileDown, Power, Download, ChevronRight, Trash, Send, BellRing, Settings, Swords,
  } from '@lucide/svelte';
  import { tienda, type AvisoPC } from '../../lib/tienda.svelte';
  import { conexion } from '../../lib/api';
  import { descargar } from '../../lib/archivos.svelte';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Boton from '../../lib/ui/Boton.svelte';
  import Vacio from '../../lib/ui/Vacio.svelte';

  const ICONOS = { tarea: ListTodo, seguridad: ShieldAlert, programada: CalendarClock, archivo: FileDown, pc: Power, minecraft: Swords };

  let permiso = $state(typeof Notification !== 'undefined' ? Notification.permission : 'denied');
  const puedePedir = $derived(!tienda.esLocal && !conexion.android && typeof Notification !== 'undefined' && permiso === 'default');
  let probando = $state(false);
  let vaciando = $state(false);

  const grupos = $derived.by(() => {
    const hoy = new Date();
    hoy.setHours(0, 0, 0, 0);
    const ayer = hoy.getTime() / 1000 - 86400;
    const res: { titulo: string; avisos: AvisoPC[] }[] = [];
    for (const a of tienda.notificaciones) {
      const t = a.ts >= hoy.getTime() / 1000 ? 'Hoy' : a.ts >= ayer ? 'Ayer'
        : new Date(a.ts * 1000).toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric', month: 'long' });
      const g = res.at(-1);
      if (g && g.titulo === t) g.avisos.push(a);
      else res.push({ titulo: t, avisos: [a] });
    }
    return res;
  });

  const hora = (ts: number) => new Date(ts * 1000).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' });

  function ir(ruta: string) {
    tienda.verAvisos(false);
    location.hash = ruta;
  }

  async function bajar(a: AvisoPC) {
    try {
      await descargar({ envio: a.envio! });
    } catch (e) {
      tienda.avisar('error', (e as Error).message);
    }
  }

  async function pedirPermiso() {
    permiso = await Notification.requestPermission();
    if (permiso === 'granted') tienda.avisar('ok', 'Avisos activados', 'Te avisaré aunque tengas esta pestaña en segundo plano.');
  }

  async function probar() {
    probando = true;
    const r = await tienda.hacer<{ enviado: boolean; motivo: string | null }>('POST', '/api/avisos/probar', {});
    probando = false;
    if (r) tienda.avisar(r.enviado ? 'ok' : 'aviso', r.enviado ? 'Aviso enviado al móvil' : 'No se envió', r.enviado ? 'Debería llegarte en unos segundos.' : r.motivo ?? '');
  }

  async function vaciar() {
    vaciando = true;
    const r = await tienda.hacer('DELETE', '/api/avisos');
    vaciando = false;
    if (r) tienda.notificaciones = [];
  }
</script>

<Hoja bind:abierta={tienda.centroAvisos} titulo="Avisos" subtitulo="Lo que ha pasado en {tienda.pc?.nombre ?? 'tu PC'}" ancho={500}>
  {#if puedePedir}
    <div class="permiso">
      <BellRing size={18} />
      <span>¿Avisarte también cuando esta pestaña no está a la vista?</span>
      <Boton tam="s" variante="primario" onclick={pedirPermiso}>Activar</Boton>
    </div>
  {/if}

  {#if grupos.length}
    {#each grupos as g (g.titulo)}
      <h4 class="dia">{g.titulo}</h4>
      <ul class="lista">
        {#each g.avisos as a (a.id)}
          {@const Icono = ICONOS[a.tipo] ?? Power}
          <li class="aviso {a.nivel}">
            <span class="icono"><Icono size={17} /></span>
            <div class="texto">
              <div class="arriba"><strong>{a.titulo}</strong><span class="hora terciario">{hora(a.ts)}</span></div>
              {#if a.texto}<p class="secundario">{a.texto}</p>{/if}
              {#if a.tipo === 'archivo' && a.envio && !tienda.esLocal}
                <button class="accion" onclick={() => bajar(a)}><Download size={14} /> Descargar</button>
              {:else if a.tipo === 'tarea'}
                <button class="accion" onclick={() => ir('#/inicio')}>Ver en Inicio <ChevronRight size={14} /></button>
              {:else if a.tipo === 'seguridad'}
                <button class="accion" onclick={() => ir('#/dispositivos')}>Ver dispositivos <ChevronRight size={14} /></button>
              {:else if a.tipo === 'minecraft'}
                <button class="accion" onclick={() => ir('#/minecraft')}>Ver el bot <ChevronRight size={14} /></button>
              {:else if a.tipo === 'programada'}
                <button class="accion" onclick={() => ir('#/tareas/programadas')}>Ver programadas <ChevronRight size={14} /></button>
              {/if}
            </div>
          </li>
        {/each}
      </ul>
    {/each}
  {:else}
    <Vacio icono={BellOff} titulo="Sin avisos" texto="Aquí verás cuando termine una tarea, se vincule un dispositivo nuevo o te llegue un archivo." />
  {/if}

  {#snippet pie()}
    <div class="pie">
      <Boton tam="s" variante="fantasma" icono={Settings} onclick={() => ir('#/ajustes/avisos')}>Elegir avisos</Boton>
      <span class="hueco"></span>
      {#if tienda.esLocal}
        <Boton tam="s" icono={Send} cargando={probando} onclick={probar}>Probar en el móvil</Boton>
      {/if}
      {#if tienda.notificaciones.length}
        <Boton tam="s" variante="fantasma" icono={Trash} cargando={vaciando} onclick={vaciar}>Vaciar</Boton>
      {/if}
    </div>
  {/snippet}
</Hoja>

<style>
  .permiso {
    display: flex; align-items: center; gap: 12px; padding: 12px 14px; margin-bottom: 14px; border-radius: 14px;
    background: linear-gradient(90deg, rgba(34, 211, 238, 0.1), rgba(139, 92, 246, 0.1)); border: 1px solid rgba(34, 211, 238, 0.2);
    font-size: 13.5px;
  }
  .permiso :global(svg) { flex: none; color: var(--acento); }
  .permiso span { flex: 1; }
  .dia { margin: 14px 0 6px; font-size: 12px; font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase; color: var(--texto-3); }
  .dia:first-of-type { margin-top: 0; }
  .lista { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
  .aviso { display: flex; gap: 12px; padding: 10px 8px; border-radius: 12px; }
  .aviso:hover { background: var(--superficie); }
  .icono {
    flex: none; display: grid; place-items: center; width: 34px; height: 34px; border-radius: 11px;
    background: var(--superficie-2); color: var(--acento);
  }
  .ok .icono { background: var(--ok-suave); color: var(--ok); }
  .aviso.aviso .icono { background: var(--aviso-suave); color: var(--aviso); }
  .error .icono { background: var(--error-suave); color: var(--error); }
  .texto { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .arriba { display: flex; align-items: baseline; gap: 10px; }
  .arriba strong { flex: 1; min-width: 0; font-size: 14px; font-weight: 580; }
  .hora { flex: none; font-size: 12px; font-variant-numeric: tabular-nums; }
  .texto p { font-size: 13px; line-height: 1.45; white-space: pre-line; overflow-wrap: anywhere; }
  .accion {
    align-self: flex-start; display: inline-flex; align-items: center; gap: 5px; margin-top: 4px; padding: 4px 10px 4px 9px;
    border: 1px solid var(--borde-2); border-radius: 99px; background: var(--superficie-2); color: var(--texto); font-size: 12.5px; font-weight: 540;
  }
  .accion:hover { border-color: rgba(34, 211, 238, 0.4); color: var(--acento); }
  .pie { display: flex; align-items: center; gap: 8px; width: 100%; flex-wrap: wrap; }
  .hueco { flex: 1; }
</style>
