<script lang="ts">
  import { onMount } from 'svelte';
  import { Circle, Clapperboard, Play, Pencil, Trash, Square, MonitorSmartphone, Monitor, Hand, Gauge, Repeat } from '@lucide/svelte';
  import { tienda, type Macro } from '../../lib/tienda.svelte';
  import { patch, post } from '../../lib/api';
  import { duracion, haceCuanto } from '../../lib/formato';
  import Boton from '../../lib/ui/Boton.svelte';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Campo from '../../lib/ui/Campo.svelte';
  import Segmentado from '../../lib/ui/Segmentado.svelte';
  import Vacio from '../../lib/ui/Vacio.svelte';

  onMount(() => tienda.cargarMacros().catch(() => {}));

  const ORIGEN: Record<string, { texto: string; icono: typeof Monitor }> = {
    pc: { texto: 'Grabada en el PC', icono: Monitor },
    remoto: { texto: 'Grabada a distancia', icono: MonitorSmartphone },
    manual: { texto: 'Hecha a mano', icono: Hand },
  };
  const VELOCIDADES = [{ valor: '0.5', etiqueta: '½×' }, { valor: '1', etiqueta: '1×' }, { valor: '2', etiqueta: '2×' }, { valor: '4', etiqueta: '4×' }];

  const sonando = $derived(tienda.macroSonando);
  const grabando = $derived(tienda.grabacion && (tienda.grabacion.estado === 'cuenta' || tienda.grabacion.estado === 'grabando'));
  let empezando = $state(false);
  let lanzando = $state('');

  async function grabarEnPC() {
    empezando = true;
    const r = await tienda.hacer('POST', '/api/macros/grabar', { cuenta: 3 });
    empezando = false;
    if (r) tienda.avisar('info', 'Grabando en 3 segundos', 'La ventana se aparta. Haz lo que quieras grabar y pulsa F12 para terminar.', 6000);
  }

  async function reproducir(m: Macro) {
    lanzando = m.id;
    await tienda.hacer('POST', `/api/macros/${m.id}/reproducir`, {});
    lanzando = '';
  }

  // ---- editar ----
  let editando = $state<Macro | null>(null);
  let hojaEditar = $state(false);
  let nombre = $state('');
  let velocidad = $state('1');
  let repeticiones = $state<number | string>(1);
  let guardando = $state(false);
  let error = $state<string | null>(null);

  function editar(m: Macro) {
    editando = m;
    nombre = m.nombre;
    velocidad = String(m.velocidad ?? 1);
    if (!VELOCIDADES.some((v) => v.valor === velocidad)) velocidad = '1';
    repeticiones = m.repeticiones ?? 1;
    error = null;
    hojaEditar = true;
  }

  async function guardar() {
    if (!editando) return;
    guardando = true;
    try {
      const r = await patch<{ macro: Macro }>(`/api/macros/${editando.id}`, {
        nombre: nombre.trim(), velocidad: Number(velocidad), repeticiones: Number(repeticiones) || 0,
      });
      tienda.macros = tienda.macros.map((x) => (x.id === r.macro.id ? r.macro : x));
      hojaEditar = false;
    } catch (e) {
      error = (e as Error).message;
    } finally {
      guardando = false;
    }
  }

  let aBorrar = $state<Macro | null>(null);
  let hojaBorrar = $state(false);
  async function borrar() {
    if (!aBorrar) return;
    const r = await tienda.hacer('DELETE', `/api/macros/${aBorrar.id}`, undefined, 'Macro borrada');
    if (r) tienda.macros = tienda.macros.filter((x) => x.id !== aBorrar!.id);
    hojaBorrar = false;
  }

  const pasos = (n: number) => (n === 1 ? '1 paso' : `${n} pasos`);
  const dura = (s: number) => (s < 1 ? 'al momento' : duracion(s));
</script>

<div class="pestana">
  <div class="barra">
    <p class="secundario pequeno explica">Graba lo que haces con el ratón y el teclado, y que el PC lo repita igual cuando quieras.</p>
    <div class="fila">
      {#if tienda.esLocal}
        <Boton variante="primario" icono={Circle} cargando={empezando} deshabilitado={!!grabando || !!sonando} onclick={grabarEnPC}>Grabar en este PC</Boton>
      {:else}
        <Boton variante="primario" icono={Circle} deshabilitado={!!sonando} onclick={() => (location.hash = '#/pantalla/grabar')}>Grabar desde la pantalla</Boton>
      {/if}
    </div>
  </div>

  {#if sonando}
    <div class="sonando" role="status">
      <span class="ecualizador" aria-hidden="true"><i></i><i></i><i></i></span>
      <div class="texto">
        <strong>Reproduciendo «{sonando.nombre}»</strong>
        <span class="terciario diminuto">Paso {sonando.paso} de {sonando.total}{sonando.reps !== 1 ? ` · vuelta ${sonando.rep}${sonando.reps ? ` de ${sonando.reps}` : ' (sin fin)'}` : ''}{sonando.velocidad !== 1 ? ` · ${sonando.velocidad}×` : ''}</span>
        <div class="barra-progreso"><span style="width: {sonando.total ? Math.round((sonando.paso / sonando.total) * 100) : 0}%"></span></div>
      </div>
      <Boton tam="s" variante="peligro" icono={Square} onclick={() => post('/api/macros/detener')}>Detener</Boton>
    </div>
  {/if}

  {#if tienda.macros.length}
    <ul class="lista">
      {#each tienda.macros as m (m.id)}
        {@const o = ORIGEN[m.origen] ?? ORIGEN.manual}
        {@const I = o.icono}
        <li class="macro" class:activa={sonando?.id === m.id}>
          <div class="arriba">
            <span class="icono"><Clapperboard size={18} /></span>
            <div class="titulo">
              <h3>{m.nombre}</h3>
              <span class="terciario diminuto"><I size={12} /> {o.texto} · {haceCuanto(m.creada)}</span>
            </div>
          </div>
          <div class="meta terciario diminuto numeros">
            <span>{pasos(m.n_pasos)}</span>
            <span>{dura(m.duracion / 1000 / (m.velocidad || 1))}</span>
            {#if m.velocidad !== 1}<span><Gauge size={12} /> {m.velocidad}×</span>{/if}
            {#if m.repeticiones !== 1}<span><Repeat size={12} /> {m.repeticiones === 0 ? 'sin fin' : `${m.repeticiones} veces`}</span>{/if}
          </div>
          <div class="acciones">
            {#if sonando?.id === m.id}
              <Boton tam="s" variante="peligro" icono={Square} onclick={() => post('/api/macros/detener')}>Detener</Boton>
            {:else}
              <Boton tam="s" variante="primario" icono={Play} cargando={lanzando === m.id} deshabilitado={!!sonando || tienda.ocupado || !!grabando}
                onclick={() => reproducir(m)}>Reproducir</Boton>
            {/if}
            <Boton tam="s" variante="fantasma" icono={Pencil} onclick={() => editar(m)}>Ajustar</Boton>
            <Boton tam="s" variante="fantasma" icono={Trash} titulo="Borrar" onclick={() => { aBorrar = m; hojaBorrar = true; }} />
          </div>
        </li>
      {/each}
    </ul>
  {:else}
    <Vacio icono={Clapperboard} titulo="Aún no tienes macros"
      texto={tienda.esLocal ? 'Pulsa «Grabar en este PC», haz lo que quieras repetir y pulsa F12 para terminar.'
        : 'Abre la pantalla del PC, pulsa el botón de grabar y haz lo que quieras repetir.'} />
  {/if}
</div>

<Hoja bind:abierta={hojaEditar} titulo="Ajustar la macro" subtitulo={editando ? `${pasos(editando.n_pasos)} · ${dura(editando.duracion / 1000)} a velocidad normal` : undefined} ancho={460}>
  <form class="formulario" onsubmit={(e) => { e.preventDefault(); guardar(); }}>
    <Campo etiqueta="Nombre" bind:valor={nombre} maxlength={80} />
    <div class="campo">
      <span class="etiqueta">Velocidad</span>
      <Segmentado ancho tam="s" opciones={VELOCIDADES} bind:valor={velocidad} etiqueta="Velocidad" />
      <span class="ayuda">Más rápido ahorra tiempo, pero algunos programas necesitan sus esperas.</span>
    </div>
    <Campo etiqueta="Repeticiones" tipo="number" min={0} max={10000} bind:valor={repeticiones} ayuda="0 = sin fin, hasta que pulses Detener." />
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  </form>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (hojaEditar = false)}>Cancelar</Boton>
    <Boton variante="primario" cargando={guardando} onclick={guardar}>Guardar</Boton>
  {/snippet}
</Hoja>

<Hoja bind:abierta={hojaBorrar} titulo="¿Borrar «{aBorrar?.nombre}»?" subtitulo="Si algún botón o programación la usa, dejará de funcionar." ancho={420}>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (hojaBorrar = false)}>Cancelar</Boton>
    <Boton variante="peligro" icono={Trash} onclick={borrar}>Borrar</Boton>
  {/snippet}
</Hoja>

<style>
  .pestana { display: flex; flex-direction: column; gap: 18px; }
  .barra { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .explica { flex: 1; min-width: 220px; }
  .sonando {
    display: flex; align-items: center; gap: 14px; padding: 14px 16px; border-radius: var(--radio-l);
    background: linear-gradient(90deg, rgba(139, 92, 246, 0.14), rgba(34, 211, 238, 0.08)); border: 1px solid rgba(139, 92, 246, 0.3);
  }
  .sonando .texto { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
  .barra-progreso { height: 4px; margin-top: 4px; border-radius: 99px; background: rgba(255, 255, 255, 0.08); overflow: hidden; }
  .barra-progreso span { display: block; height: 100%; background: var(--degradado); transition: width 300ms; }
  .ecualizador { display: flex; align-items: flex-end; gap: 3px; width: 22px; height: 20px; }
  .ecualizador i { flex: 1; background: #a78bfa; border-radius: 2px; animation: eq 0.9s ease-in-out infinite; }
  .ecualizador i:nth-child(2) { animation-delay: -0.3s; }
  .ecualizador i:nth-child(3) { animation-delay: -0.6s; }
  @keyframes eq { 0%, 100% { height: 30%; } 50% { height: 100%; } }
  .lista { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; }
  .macro {
    display: flex; flex-direction: column; gap: 12px; padding: 18px; border-radius: var(--radio-l); background: var(--superficie);
    border: 1px solid var(--borde); box-shadow: var(--sombra); animation: aparecer var(--suave) both;
  }
  .macro.activa { border-color: rgba(139, 92, 246, 0.5); }
  .arriba { display: flex; align-items: center; gap: 12px; }
  .icono {
    flex: none; display: grid; place-items: center; width: 38px; height: 38px; border-radius: 12px;
    background: linear-gradient(135deg, rgba(139, 92, 246, 0.2), rgba(34, 211, 238, 0.12)); color: #a78bfa;
  }
  .titulo { min-width: 0; display: flex; flex-direction: column; gap: 1px; }
  .titulo h3 { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 15.5px; }
  .titulo span { display: inline-flex; align-items: center; gap: 4px; }
  .meta { display: flex; gap: 12px; flex-wrap: wrap; }
  .meta span { display: inline-flex; align-items: center; gap: 4px; }
  .acciones { display: flex; gap: 6px; margin-top: auto; }
  .acciones :global(:last-child) { margin-left: auto; }
  .formulario { display: flex; flex-direction: column; gap: 18px; }
  .campo { display: flex; flex-direction: column; gap: 7px; }
  .etiqueta { font-weight: 520; font-size: 14px; }
  .ayuda { color: var(--texto-3); font-size: 12.5px; }
  .error { color: var(--error); font-size: 13.5px; }
</style>
