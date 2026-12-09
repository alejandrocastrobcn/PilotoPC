<script lang="ts">
  import { onMount } from 'svelte';
  import {
    Plus, CalendarClock, Play, Pencil, Trash, ListTodo, Clapperboard, Zap, CircleCheck, CircleAlert, Hourglass, Power,
  } from '@lucide/svelte';
  import { tienda, type Programa, type Cuando, type QueProgramado, type Accion } from '../../lib/tienda.svelte';
  import { put } from '../../lib/api';
  import { haceCuanto } from '../../lib/formato';
  import Boton from '../../lib/ui/Boton.svelte';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Campo from '../../lib/ui/Campo.svelte';
  import Selector from '../../lib/ui/Selector.svelte';
  import Segmentado from '../../lib/ui/Segmentado.svelte';
  import Interruptor from '../../lib/ui/Interruptor.svelte';
  import Vacio from '../../lib/ui/Vacio.svelte';

  onMount(() => {
    tienda.cargarProgramas().catch(() => {});
    if (!tienda.macros.length) tienda.cargarMacros().catch(() => {});
    if (!tienda.catalogo.length) tienda.cargarBotones().catch(() => {});
  });

  const DIAS = ['L', 'M', 'X', 'J', 'V', 'S', 'D'];
  const DIAS_LARGO = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'];
  const CADA = [5, 10, 15, 30, 60, 120, 240, 480, 1440];

  function cuandoSera(ts: number | null): string {
    if (!ts) return '';
    const d = new Date(ts * 1000);
    const ahora = new Date();
    const min = Math.round((ts * 1000 - ahora.getTime()) / 60000);
    const hora = d.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' });
    if (min < 1) return 'ahora mismo';
    if (min < 60) return `en ${min} min`;
    const manana = new Date(ahora);
    manana.setDate(ahora.getDate() + 1);
    if (d.toDateString() === ahora.toDateString()) return `hoy a las ${hora}`;
    if (d.toDateString() === manana.toDateString()) return `mañana a las ${hora}`;
    const dias = (d.getTime() - ahora.getTime()) / 86400000;
    if (dias < 7) return `el ${DIAS_LARGO[(d.getDay() + 6) % 7]} a las ${hora}`;
    return d.toLocaleDateString('es-ES', { day: 'numeric', month: 'long' }) + ` a las ${hora}`;
  }

  const iconoQue = (q: QueProgramado) => (q.tipo === 'tarea' ? ListTodo : q.tipo === 'macro' ? Clapperboard : Zap);

  // ------------------------------------------------------------------ editor ----
  type TipoCuando = Cuando['tipo'];
  let abierta = $state(false);
  let id = $state<string | null>(null);
  let nombre = $state('');
  let tipoQue = $state<QueProgramado['tipo']>('tarea');
  let tarea = $state('');
  let macro = $state('');
  let accion = $state('');            // «s:id» acción del PC · «b:id» botón propio
  let tipoCuando = $state<TipoCuando>('diario');
  let fecha = $state('');
  let hora = $state('08:00');
  let dias = $state<number[]>([0, 1, 2, 3, 4]);
  let minutos = $state(60);
  let ventana = $state(false);
  let desde = $state('09:00');
  let hasta = $state('18:00');
  let avisar = $state(true);
  let recuperar = $state(false);
  let guardando = $state(false);
  let error = $state<string | null>(null);

  const opcionesAccion = $derived([
    ...tienda.catalogo.map((c) => ({ valor: `s:${c.id}`, etiqueta: c.nombre })),
    ...tienda.botones.filter((b) => b.accion.tipo !== 'sistema').map((b) => ({ valor: `b:${b.id}`, etiqueta: `Botón «${b.nombre}»` })),
  ]);

  function hoyMas(dias = 0) {
    const d = new Date(Date.now() + dias * 86400000);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }

  function abrir(p: Programa | null) {
    id = p?.id ?? null;
    nombre = p?.nombre ?? '';
    error = null;
    const q = p?.que;
    tipoQue = q?.tipo ?? (tienda.tareas.length ? 'tarea' : tienda.macros.length ? 'macro' : 'accion');
    tarea = q?.tipo === 'tarea' ? q.nombre : (tienda.tareas[0]?.nombre ?? '');
    macro = q?.tipo === 'macro' ? q.id : (tienda.macros[0]?.id ?? '');
    accion = q?.tipo === 'accion'
      ? (q.accion.tipo === 'sistema' ? `s:${q.accion.id}` : `b:${tienda.botones.find((b) => JSON.stringify(b.accion) === JSON.stringify(q.accion))?.id ?? ''}`)
      : 's:volumen_subir';
    const c = p?.cuando;
    tipoCuando = c?.tipo ?? 'diario';
    hora = c && 'hora' in c ? c.hora : '08:00';
    fecha = c?.tipo === 'una_vez' ? c.fecha : hoyMas(1);
    dias = c?.tipo === 'semanal' ? [...c.dias] : [0, 1, 2, 3, 4];
    minutos = c?.tipo === 'cada' ? c.minutos : 60;
    ventana = c?.tipo === 'cada' && !!c.desde;
    desde = c?.tipo === 'cada' && c.desde ? c.desde : '09:00';
    hasta = c?.tipo === 'cada' && c.hasta ? c.hasta : '18:00';
    avisar = p?.avisar ?? true;
    recuperar = p?.recuperar ?? false;
    abierta = true;
  }

  function construirQue(): QueProgramado | string {
    if (tipoQue === 'tarea') return tarea ? { tipo: 'tarea', nombre: tarea } : 'Primero guarda alguna tarea.';
    if (tipoQue === 'macro') return macro ? { tipo: 'macro', id: macro } : 'Primero graba alguna macro.';
    if (accion.startsWith('s:')) return { tipo: 'accion', accion: { tipo: 'sistema', id: accion.slice(2) } };
    const b = tienda.botones.find((x) => x.id === accion.slice(2));
    return b ? { tipo: 'accion', accion: b.accion as Accion } : 'Elige qué hacer.';
  }

  function construirCuando(): Cuando | string {
    switch (tipoCuando) {
      case 'una_vez': return fecha ? { tipo: 'una_vez', fecha, hora } : 'Elige el día.';
      case 'diario': return { tipo: 'diario', hora };
      case 'semanal': return dias.length ? { tipo: 'semanal', hora, dias: [...dias].sort() } : 'Elige al menos un día.';
      case 'cada': return { tipo: 'cada', minutos, ...(ventana ? { desde, hasta } : {}) };
      case 'al_iniciar': return { tipo: 'al_iniciar' };
    }
  }

  async function guardar() {
    const que = construirQue();
    const cuando = construirCuando();
    if (typeof que === 'string') return (error = que);
    if (typeof cuando === 'string') return (error = cuando);
    guardando = true;
    error = null;
    try {
      await put('/api/programas', { programa: { ...(id ? { id } : {}), nombre: nombre.trim(), que, cuando, avisar, recuperar, activo: true } });
      await tienda.cargarProgramas();
      abierta = false;
      tienda.avisar('ok', id ? 'Programación cambiada' : 'Programado');
    } catch (e) {
      error = (e as Error).message;
    } finally {
      guardando = false;
    }
  }

  async function activar(p: Programa, activo: boolean) {
    const r = await tienda.hacer<{ programa: Programa }>('PATCH', `/api/programas/${p.id}`, { activo });
    if (r) tienda.programas = tienda.programas.map((x) => (x.id === p.id ? r.programa : x));
  }

  let lanzando = $state('');
  async function ahora(p: Programa) {
    lanzando = p.id;
    await tienda.hacer('POST', `/api/programas/${p.id}/ahora`, {}, 'Hecho ahora');
    lanzando = '';
  }

  let aBorrar = $state<Programa | null>(null);
  let hojaBorrar = $state(false);
  async function borrar() {
    if (!aBorrar) return;
    const r = await tienda.hacer('DELETE', `/api/programas/${aBorrar.id}`, undefined, 'Programación borrada');
    if (r) tienda.programas = tienda.programas.filter((x) => x.id !== aBorrar!.id);
    hojaBorrar = false;
  }
</script>

<div class="pestana">
  <div class="barra">
    <p class="secundario pequeno explica">Que el PC lo haga solo: a una hora, ciertos días o cada cierto tiempo. Usa la hora del PC.</p>
    <Boton variante="primario" icono={Plus} onclick={() => abrir(null)}>Programar</Boton>
  </div>

  {#if tienda.programas.length}
    <ul class="lista">
      {#each tienda.programas as p (p.id)}
        {@const I = iconoQue(p.que)}
        <li class="programa" class:pausado={!p.activo}>
          <span class="icono"><I size={18} /></span>
          <div class="cuerpo">
            <div class="arriba">
              <h3>{p.nombre || p.que_texto}</h3>
              <Interruptor activo={p.activo} nombre="Activar {p.nombre || p.que_texto}" alCambiar={(v) => activar(p, v)} />
            </div>
            {#if p.nombre}<span class="terciario diminuto">{p.que_texto}</span>{/if}
            <p class="cuando"><CalendarClock size={14} /> {p.descripcion}</p>
            <div class="estado diminuto">
              {#if p.esperando}
                <span class="chip aviso"><Hourglass size={12} /> Esperando a que el PC esté libre</span>
              {:else if p.activo && p.proxima}
                <span class="chip">Próxima: {cuandoSera(p.proxima)}</span>
              {:else if p.activo && p.cuando.tipo === 'al_iniciar'}
                <span class="chip"><Power size={12} /> Al encender el PC</span>
              {:else if !p.activo}
                <span class="chip apagado">En pausa</span>
              {/if}
              {#if p.ultima}
                <span class="ultima" class:mal={!p.ultima.ok} title={p.ultima.texto}>
                  {#if p.ultima.ok}<CircleCheck size={12} />{:else}<CircleAlert size={12} />{/if}
                  {haceCuanto(p.ultima.ts)}{p.ultima.texto ? ` · ${p.ultima.texto}` : ''}
                </span>
              {/if}
            </div>
            <div class="acciones">
              <Boton tam="s" icono={Play} cargando={lanzando === p.id} deshabilitado={tienda.ocupado} onclick={() => ahora(p)}>Hacer ahora</Boton>
              <Boton tam="s" variante="fantasma" icono={Pencil} onclick={() => abrir(p)}>Editar</Boton>
              <Boton tam="s" variante="fantasma" icono={Trash} titulo="Borrar" onclick={() => { aBorrar = p; hojaBorrar = true; }} />
            </div>
          </div>
        </li>
      {/each}
    </ul>
  {:else}
    <Vacio icono={CalendarClock} titulo="Nada programado"
      texto="Por ejemplo: «cada día a las 8:00, abre mi correo», «de lunes a viernes a las 23:00, apaga el PC» o «cada 30 minutos, guarda el trabajo».">
      <Boton variante="primario" icono={Plus} onclick={() => abrir(null)}>Programar algo</Boton>
    </Vacio>
  {/if}
</div>

<Hoja bind:abierta titulo={id ? 'Editar programación' : 'Programar'} ancho={560}>
  <div class="formulario">
    <section>
      <span class="etiqueta">Qué</span>
      <Segmentado ancho tam="s" bind:valor={tipoQue} etiqueta="Qué hacer" opciones={[
        { valor: 'tarea', etiqueta: 'Una tarea', icono: ListTodo },
        { valor: 'macro', etiqueta: 'Una macro', icono: Clapperboard },
        { valor: 'accion', etiqueta: 'Una acción', icono: Zap },
      ]} />
      {#if tipoQue === 'tarea'}
        {#if tienda.tareas.length}<Selector bind:valor={tarea} opciones={tienda.tareas.map((t) => ({ valor: t.nombre, etiqueta: t.nombre }))} />
        {:else}<p class="secundario pequeno">Aún no tienes tareas guardadas: créalas en «Guardadas».</p>{/if}
      {:else if tipoQue === 'macro'}
        {#if tienda.macros.length}<Selector bind:valor={macro} opciones={tienda.macros.map((m) => ({ valor: m.id, etiqueta: m.nombre }))} />
        {:else}<p class="secundario pequeno">Aún no tienes macros: grábalas en «Macros».</p>{/if}
      {:else}
        <Selector bind:valor={accion} opciones={opcionesAccion} />
      {/if}
    </section>

    <section>
      <span class="etiqueta">Cuándo</span>
      <div class="cuandos" role="radiogroup" aria-label="Cuándo">
        {#each [['una_vez', 'Una vez'], ['diario', 'Cada día'], ['semanal', 'Ciertos días'], ['cada', 'Cada cierto tiempo'], ['al_iniciar', 'Al encender']] as [v, e] (v)}
          <button role="radio" aria-checked={tipoCuando === v} class:activo={tipoCuando === v} onclick={() => (tipoCuando = v as TipoCuando)}>{e}</button>
        {/each}
      </div>
      {#if tipoCuando === 'una_vez'}
        <div class="dos">
          <Campo etiqueta="Día" tipo="date" bind:valor={fecha} min={hoyMas()} />
          <Campo etiqueta="Hora" tipo="time" bind:valor={hora} />
        </div>
      {:else if tipoCuando === 'diario'}
        <Campo etiqueta="Hora" tipo="time" bind:valor={hora} />
      {:else if tipoCuando === 'semanal'}
        <div class="dias" role="group" aria-label="Días de la semana">
          {#each DIAS as d, i (i)}
            <button class:activo={dias.includes(i)} aria-pressed={dias.includes(i)} aria-label={DIAS_LARGO[i]}
              onclick={() => (dias = dias.includes(i) ? dias.filter((x) => x !== i) : [...dias, i])}>{d}</button>
          {/each}
        </div>
        <div class="atajos-dias">
          <button onclick={() => (dias = [0, 1, 2, 3, 4])}>Laborables</button>
          <button onclick={() => (dias = [5, 6])}>Fin de semana</button>
          <button onclick={() => (dias = [0, 1, 2, 3, 4, 5, 6])}>Todos</button>
        </div>
        <Campo etiqueta="Hora" tipo="time" bind:valor={hora} />
      {:else if tipoCuando === 'cada'}
        <Selector valor={String(minutos)} alCambiar={(v) => (minutos = Number(v))}
          opciones={[...new Set([...CADA, minutos])].sort((a, b) => a - b).map((m) => ({ valor: String(m), etiqueta: m < 60 ? `Cada ${m} minutos` : m === 60 ? 'Cada hora' : m % 1440 === 0 ? `Cada ${m / 1440 === 1 ? 'día' : `${m / 1440} días`}` : `Cada ${m / 60} horas` }))} />
        <Interruptor etiqueta="Solo en un horario" ayuda="Por ejemplo, solo mientras trabajas." bind:activo={ventana} />
        {#if ventana}
          <div class="dos">
            <Campo etiqueta="Desde" tipo="time" bind:valor={desde} />
            <Campo etiqueta="Hasta" tipo="time" bind:valor={hasta} />
          </div>
        {/if}
      {:else}
        <p class="secundario pequeno">Un minuto después de que PilotoPC arranque (al encender el PC, si tienes activado «Abrir al encender el PC»).</p>
      {/if}
    </section>

    <Campo etiqueta="Nombre (opcional)" bind:valor={nombre} maxlength={80} marcador="Ej.: Apagar por la noche" />
    <div class="interruptores">
      <Interruptor etiqueta="Avisarme si falla" bind:activo={avisar} />
      {#if tipoCuando !== 'al_iniciar' && tipoCuando !== 'cada'}
        <Interruptor etiqueta="Si el PC estaba apagado, hacerlo al encender" ayuda="Si no, se lo salta y espera a la siguiente vez." bind:activo={recuperar} />
      {/if}
    </div>
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  </div>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (abierta = false)}>Cancelar</Boton>
    <Boton variante="primario" cargando={guardando} onclick={guardar}>{id ? 'Guardar' : 'Programar'}</Boton>
  {/snippet}
</Hoja>

<Hoja bind:abierta={hojaBorrar} titulo="¿Borrar «{aBorrar?.nombre || aBorrar?.que_texto}»?" subtitulo="Dejará de hacerse solo." ancho={420}>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (hojaBorrar = false)}>Cancelar</Boton>
    <Boton variante="peligro" icono={Trash} onclick={borrar}>Borrar</Boton>
  {/snippet}
</Hoja>

<style>
  .pestana { display: flex; flex-direction: column; gap: 18px; }
  .barra { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .explica { flex: 1; min-width: 220px; }
  .lista { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 14px; }
  .programa {
    display: flex; gap: 14px; padding: 18px; border-radius: var(--radio-l); background: var(--superficie); border: 1px solid var(--borde);
    box-shadow: var(--sombra); animation: aparecer var(--suave) both; transition: opacity var(--suave);
  }
  .programa.pausado { opacity: 0.62; }
  .icono {
    flex: none; display: grid; place-items: center; width: 40px; height: 40px; border-radius: 12px;
    background: linear-gradient(135deg, rgba(34, 211, 238, 0.16), rgba(139, 92, 246, 0.16)); color: var(--acento);
  }
  .cuerpo { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
  .arriba { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: -6px; }
  .arriba h3 { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 15.5px; }
  .cuando { display: flex; align-items: center; gap: 6px; font-size: 14px; font-weight: 520; }
  .cuando :global(svg) { color: var(--acento); flex: none; }
  .estado { display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; }
  .chip { display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; border-radius: 99px; background: var(--acento-suave); color: var(--acento); font-weight: 560; }
  .chip.aviso { background: var(--aviso-suave); color: var(--aviso); }
  .chip.apagado { background: var(--superficie-3); color: var(--texto-2); }
  .ultima { display: inline-flex; align-items: center; gap: 5px; color: var(--texto-3); max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ultima :global(svg) { flex: none; color: var(--ok); }
  .ultima.mal :global(svg) { color: var(--error); }
  .acciones { display: flex; gap: 6px; margin-top: 6px; }
  .acciones :global(:last-child) { margin-left: auto; }

  .formulario { display: flex; flex-direction: column; gap: 20px; }
  section { display: flex; flex-direction: column; gap: 10px; }
  .etiqueta { font-weight: 600; font-size: 14px; }
  .cuandos { display: flex; flex-wrap: wrap; gap: 6px; }
  .cuandos button, .dias button, .atajos-dias button {
    height: 36px; padding: 0 13px; border-radius: 11px; border: 1px solid var(--borde-2); background: var(--fondo-2);
    color: var(--texto-2); font-size: 13.5px; font-weight: 530;
  }
  .cuandos button.activo, .dias button.activo { border-color: rgba(34, 211, 238, 0.55); background: var(--acento-suave); color: var(--texto); }
  .dias { display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px; }
  .dias button { padding: 0; height: 42px; font-size: 15px; font-weight: 600; }
  .atajos-dias { display: flex; gap: 6px; }
  .atajos-dias button { height: 28px; padding: 0 10px; font-size: 12.5px; border-radius: 99px; }
  .atajos-dias button:hover, .cuandos button:hover { color: var(--texto); }
  .dos { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .interruptores { display: flex; flex-direction: column; }
  .error { color: var(--error); font-size: 13.5px; }
</style>
