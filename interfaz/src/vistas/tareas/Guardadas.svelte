<script lang="ts">
  import { Plus, Play, Pencil, Trash, Repeat, Footprints, Timer, Globe, ListTodo } from '@lucide/svelte';
  import { tienda, type Tarea, type Modo } from '../../lib/tienda.svelte';
  import { MODOS } from '../../lib/textos';
  import { put, borrar, post } from '../../lib/api';
  import Boton from '../../lib/ui/Boton.svelte';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Campo from '../../lib/ui/Campo.svelte';
  import Segmentado from '../../lib/ui/Segmentado.svelte';
  import Vacio from '../../lib/ui/Vacio.svelte';

  let busqueda = $state('');
  const lista = $derived(
    tienda.tareas.filter((t) => !busqueda.trim() || `${t.nombre} ${t.instruccion}`.toLowerCase().includes(busqueda.trim().toLowerCase())),
  );
  const info = (modo: string) => MODOS.find((m) => m.valor === modo) ?? MODOS[0];

  // ---- editor ----
  let abierta = $state(false);
  let original = $state<string | null>(null);
  let f = $state({ nombre: '', modo: 'navegador' as Modo, instruccion: '', repeticiones: 1, intervalo: 0, max_pasos: 40, url_inicial: '' });
  let guardando = $state(false);
  let error = $state<string | null>(null);

  function nueva() {
    original = null;
    f = { nombre: '', modo: 'navegador', instruccion: '', repeticiones: 1, intervalo: 0, max_pasos: 40, url_inicial: '' };
    error = null;
    abierta = true;
  }
  function editar(t: Tarea) {
    original = t.nombre;
    f = {
      nombre: t.nombre, modo: t.modo, instruccion: t.instruccion, repeticiones: t.repeticiones ?? 1,
      intervalo: t.intervalo ?? 0, max_pasos: t.max_pasos ?? 40, url_inicial: t.url_inicial ?? '',
    };
    error = null;
    abierta = true;
  }

  async function guardar() {
    if (!f.nombre.trim()) return (error = 'Ponle un nombre.');
    if (!f.instruccion.trim()) return (error = 'Escribe qué tiene que hacer.');
    if (original !== f.nombre.trim() && tienda.tareas.some((t) => t.nombre === f.nombre.trim())) {
      return (error = 'Ya tienes una tarea con ese nombre.');
    }
    guardando = true;
    try {
      await put('/api/tareas', { ...f, nombre: f.nombre.trim() });
      if (original && original !== f.nombre.trim()) await borrar(`/api/tareas/${encodeURIComponent(original)}`);
      await tienda.cargarTareas();
      abierta = false;
      tienda.avisar('ok', original ? 'Tarea actualizada' : 'Tarea guardada');
    } catch (e) {
      error = (e as Error).message;
    } finally {
      guardando = false;
    }
  }

  // ---- borrar ----
  let aBorrar = $state<Tarea | null>(null);
  let hojaBorrar = $state(false);
  async function confirmarBorrado() {
    if (!aBorrar) return;
    const r = await tienda.hacer('DELETE', `/api/tareas/${encodeURIComponent(aBorrar.nombre)}`, undefined, 'Tarea borrada');
    if (r) await tienda.cargarTareas();
    hojaBorrar = false;
  }

  let lanzando = $state('');
  async function ejecutar(t: Tarea) {
    lanzando = t.nombre;
    try {
      await post('/api/tareas/ejecutar', { nombre: t.nombre });
      location.hash = '#/inicio';
    } catch (e) {
      tienda.avisar('error', (e as Error).message);
    } finally {
      lanzando = '';
    }
  }
</script>

<div class="pestana">
  <div class="barra">
    {#if tienda.tareas.length > 5}
      <div class="buscar"><Campo marcador="Buscar…" bind:valor={busqueda} aria-label="Buscar tareas" /></div>
    {:else}
      <p class="secundario pequeno explica">Lo que repites a menudo, listo para lanzarlo con un toque.</p>
    {/if}
    <Boton variante="primario" icono={Plus} onclick={nueva}>Nueva tarea</Boton>
  </div>

  {#if lista.length}
    <div class="rejilla">
      {#each lista as t (t.nombre)}
        {@const m = info(t.modo)}
        {@const Icono = m.icono}
        <article class="tarea">
          <div class="arriba">
            <span class="icono"><Icono size={17} /></span>
            <div class="titulo">
              <h3>{t.nombre}</h3>
              <span class="terciario diminuto">{m.etiqueta}</span>
            </div>
          </div>
          <p class="instruccion secundario">{t.instruccion}</p>
          <div class="meta terciario diminuto">
            {#if t.repeticiones !== 1}<span><Repeat size={12} /> {t.repeticiones === 0 ? 'sin fin' : `${t.repeticiones} veces`}</span>{/if}
            {#if t.intervalo}<span><Timer size={12} /> cada {t.intervalo} s</span>{/if}
            <span><Footprints size={12} /> {t.max_pasos} pasos máx.</span>
            {#if t.url_inicial}<span class="url"><Globe size={12} /> {t.url_inicial.replace(/^https?:\/\//, '')}</span>{/if}
          </div>
          <div class="acciones">
            <Boton variante="primario" tam="s" icono={Play} cargando={lanzando === t.nombre} deshabilitado={tienda.ocupado}
              onclick={() => ejecutar(t)}>Ejecutar</Boton>
            <Boton variante="fantasma" tam="s" icono={Pencil} onclick={() => editar(t)}>Editar</Boton>
            <Boton variante="fantasma" tam="s" icono={Trash} titulo="Borrar" aria-label="Borrar {t.nombre}"
              onclick={() => { aBorrar = t; hojaBorrar = true; }} />
          </div>
        </article>
      {/each}
    </div>
  {:else if busqueda}
    <Vacio titulo="Nada coincide con «{busqueda}»" />
  {:else}
    <Vacio icono={ListTodo} titulo="Aún no tienes tareas" texto="Escribe algo en Inicio y pulsa «Guardar como tarea», o crea una aquí.">
      <Boton variante="primario" icono={Plus} onclick={nueva}>Crear la primera</Boton>
    </Vacio>
  {/if}
</div>

<Hoja bind:abierta titulo={original ? 'Editar tarea' : 'Nueva tarea'} ancho={600}>
  <form class="columna formulario" onsubmit={(e) => { e.preventDefault(); guardar(); }}>
    <Campo etiqueta="Nombre" bind:valor={f.nombre} marcador="Ej.: Parte del tiempo" maxlength={80} />
    <div class="campo-modo">
      <span class="etiqueta">Dónde trabaja</span>
      <Segmentado ancho bind:valor={f.modo} etiqueta="Modo" opciones={MODOS.map((m) => ({ valor: m.valor, etiqueta: m.etiqueta, icono: m.icono }))} />
    </div>
    <label class="area">
      <span class="etiqueta">Qué tiene que hacer</span>
      <textarea bind:value={f.instruccion} rows="4" placeholder={info(f.modo).ejemplo}></textarea>
      <span class="ayuda">Usa {'{n}'} para el número de vuelta si la repites.</span>
    </label>
    <div class="tres">
      <Campo etiqueta="Repeticiones" tipo="number" min={0} max={10000} bind:valor={f.repeticiones} ayuda="0 = sin fin" />
      <Campo etiqueta="Espera entre vueltas" tipo="number" min={0} sufijo="s" bind:valor={f.intervalo} />
      <Campo etiqueta="Pasos máximos" tipo="number" min={1} max={500} bind:valor={f.max_pasos} />
    </div>
    {#if f.modo === 'navegador'}
      <Campo etiqueta="Página inicial (opcional)" bind:valor={f.url_inicial} marcador="https://…" tipo="url" />
    {/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    <button type="submit" hidden aria-hidden="true"></button>
  </form>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (abierta = false)}>Cancelar</Boton>
    <Boton variante="primario" cargando={guardando} onclick={guardar}>Guardar</Boton>
  {/snippet}
</Hoja>

<Hoja bind:abierta={hojaBorrar} titulo="¿Borrar «{aBorrar?.nombre}»?" subtitulo="No se puede deshacer." ancho={420}>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (hojaBorrar = false)}>Cancelar</Boton>
    <Boton variante="peligro" icono={Trash} onclick={confirmarBorrado}>Borrar</Boton>
  {/snippet}
</Hoja>

<style>
  .pestana { display: flex; flex-direction: column; gap: 18px; }
  .barra { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .buscar { flex: 1; min-width: 200px; max-width: 420px; }
  .explica { flex: 1; min-width: 200px; }
  .rejilla { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 16px; }
  .tarea {
    display: flex; flex-direction: column; gap: 12px; padding: 18px; border-radius: var(--radio-l); background: var(--superficie);
    border: 1px solid var(--borde); box-shadow: var(--sombra); transition: border-color var(--rapido), transform var(--rapido);
    animation: aparecer var(--suave) both;
  }
  .tarea:hover { border-color: var(--borde-2); }
  .arriba { display: flex; align-items: center; gap: 12px; }
  .icono {
    flex: none; display: grid; place-items: center; width: 38px; height: 38px; border-radius: 12px;
    background: linear-gradient(135deg, rgba(34, 211, 238, 0.16), rgba(139, 92, 246, 0.16)); color: var(--acento);
  }
  .titulo { min-width: 0; display: flex; flex-direction: column; }
  .titulo h3 { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 15.5px; }
  .instruccion {
    font-size: 14px; line-height: 1.5; display: -webkit-box; -webkit-line-clamp: 3; line-clamp: 3; -webkit-box-orient: vertical;
    overflow: hidden; overflow-wrap: anywhere; min-height: 3em;
  }
  .meta { display: flex; gap: 12px; flex-wrap: wrap; }
  .meta span { display: inline-flex; align-items: center; gap: 4px; }
  .url { max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .acciones { display: flex; gap: 6px; margin-top: auto; }
  .acciones :global(:last-child) { margin-left: auto; }

  .formulario { gap: 18px; }
  .etiqueta { font-weight: 520; font-size: 14px; }
  .campo-modo, .area { display: flex; flex-direction: column; gap: 7px; }
  textarea {
    width: 100%; min-height: 110px; padding: 12px 14px; resize: vertical; background: var(--fondo-2); border: 1px solid var(--borde-2);
    border-radius: var(--radio-s); font-size: 14.5px; line-height: 1.5; transition: border-color var(--rapido), box-shadow var(--rapido);
  }
  textarea:focus { border-color: rgba(34, 211, 238, 0.55); box-shadow: var(--anillo); }
  textarea::placeholder { color: var(--texto-3); }
  .ayuda { color: var(--texto-3); font-size: 12.5px; }
  .tres { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
  @media (max-width: 560px) { .tres { grid-template-columns: 1fr 1fr; } }
  .error { color: var(--error); font-size: 13.5px; }
</style>
