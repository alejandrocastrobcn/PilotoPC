<script lang="ts">
  import { untrack } from 'svelte';
  import {
    Plus, ChevronUp, ChevronDown, Pencil, Trash, RotateCcw, ArrowLeft, Monitor, Command, Type, ExternalLink, ListTodo,
    Clapperboard, Check, Keyboard,
  } from '@lucide/svelte';
  import { tienda, type Accion, type BotonRapido } from '../../lib/tienda.svelte';
  import { put } from '../../lib/api';
  import { icono, ICONOS_BOTON, COLORES } from '../../lib/iconos';
  import { atajoDe, nombreAtajo } from '../../lib/pantalla/teclas';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Boton from '../../lib/ui/Boton.svelte';
  import Campo from '../../lib/ui/Campo.svelte';
  import Selector from '../../lib/ui/Selector.svelte';
  import Interruptor from '../../lib/ui/Interruptor.svelte';

  let { abierta = $bindable(false) }: { abierta?: boolean } = $props();

  type TipoAccion = Accion['tipo'];
  const TIPOS: { valor: TipoAccion; etiqueta: string; icono: typeof Monitor; ayuda: string }[] = [
    { valor: 'sistema', etiqueta: 'Del PC', icono: Monitor, ayuda: 'Volumen, música, ventanas, bloquear, apagar…' },
    { valor: 'atajo', etiqueta: 'Atajo', icono: Command, ayuda: 'Pulsa una combinación de teclas en el PC.' },
    { valor: 'texto', etiqueta: 'Escribir', icono: Type, ayuda: 'Escribe un texto donde esté el cursor del PC.' },
    { valor: 'abrir', etiqueta: 'Abrir', icono: ExternalLink, ayuda: 'Una web, un programa, una carpeta o un archivo.' },
    { valor: 'tarea', etiqueta: 'Tarea', icono: ListTodo, ayuda: 'Lanza una de tus tareas guardadas con la IA.' },
    { valor: 'macro', etiqueta: 'Macro', icono: Clapperboard, ayuda: 'Repite una macro grabada.' },
  ];
  const GRUPOS = [{ id: 'sonido', titulo: 'Sonido y música' }, { id: 'ventanas', titulo: 'Ventanas' }, { id: 'energia', titulo: 'Energía' }];
  const ESPECIALES = [
    ['', '—'], ['enter', 'Intro'], ['esc', 'Esc'], ['tab', 'Tab'], ['space', 'Espacio'], ['backspace', 'Borrar ⌫'],
    ['delete', 'Supr'], ['left', '←'], ['right', '→'], ['up', '↑'], ['down', '↓'], ['home', 'Inicio'], ['end', 'Fin'],
    ['pageup', 'RePág'], ['pagedown', 'AvPág'], ['printscreen', 'ImprPant'],
    ...Array.from({ length: 12 }, (_, i) => [`f${i + 1}`, `F${i + 1}`]),
  ].map(([valor, etiqueta]) => ({ valor, etiqueta }));
  const MODS = [{ id: 'ctrl', n: 'Ctrl' }, { id: 'alt', n: 'Alt' }, { id: 'shift', n: 'Mayús' }, { id: 'win', n: 'Win' }];

  let lista = $state<BotonRapido[]>([]);
  let cambiado = $state(false);
  let guardando = $state(false);
  let error = $state<string | null>(null);

  // edición de un botón
  let editando = $state<number | null>(null);     // índice (-1 = nuevo)
  let nombre = $state('');
  let iconoSel = $state('zap');
  let color = $state('cian');
  let tipo = $state<TipoAccion>('sistema');
  let sistemaId = $state('');
  let tecla = $state('');
  let mods = $state<string[]>([]);
  let texto = $state('');
  let intro = $state(false);
  let destino = $state('');
  let tarea = $state('');
  let macro = $state('');
  let capturando = $state(false);
  let errorBoton = $state<string | null>(null);

  $effect(() => {
    if (!abierta) return;
    untrack(() => {           // solo al abrir: si otro dispositivo cambia los botones, no pisar lo que editas
      lista = tienda.botones.map((b) => ({ ...b, accion: { ...b.accion } }) as BotonRapido);
      cambiado = false;
      editando = null;
      error = null;
      if (!tienda.macros.length) tienda.cargarMacros().catch(() => {});
    });
  });

  function mover(i: number, d: number) {
    const j = i + d;
    if (j < 0 || j >= lista.length) return;
    const n = [...lista];
    [n[i], n[j]] = [n[j], n[i]];
    lista = n;
    cambiado = true;
  }
  function quitar(i: number) {
    lista = lista.filter((_, k) => k !== i);
    cambiado = true;
  }

  function abrirBoton(i: number) {
    const b = i >= 0 ? lista[i] : null;
    editando = i;
    errorBoton = null;
    capturando = false;
    nombre = b?.nombre ?? '';
    iconoSel = b?.icono ?? 'zap';
    color = b?.color ?? 'cian';
    const a = b?.accion;
    tipo = a?.tipo ?? 'sistema';
    sistemaId = a?.tipo === 'sistema' ? a.id : '';
    tecla = a?.tipo === 'atajo' ? a.tecla : '';
    mods = a?.tipo === 'atajo' ? [...a.mods] : ['ctrl'];
    texto = a?.tipo === 'texto' ? a.texto : '';
    intro = a?.tipo === 'texto' ? a.intro : false;
    destino = a?.tipo === 'abrir' ? a.destino : '';
    tarea = a?.tipo === 'tarea' ? a.nombre : (tienda.tareas[0]?.nombre ?? '');
    macro = a?.tipo === 'macro' ? a.id : (tienda.macros[0]?.id ?? '');
  }

  function elegirSistema(id: string) {
    const anterior = tienda.catalogo.find((c) => c.id === sistemaId);
    const c = tienda.catalogo.find((x) => x.id === id)!;
    sistemaId = id;
    if (!nombre.trim() || nombre === anterior?.nombre) nombre = c.nombre;
    if (anterior ? iconoSel === anterior.icono : true) iconoSel = c.icono;
  }

  function capturar(e: KeyboardEvent) {
    if (!capturando) return;
    if (e.key === 'Tab') return;
    e.preventDefault();
    const a = atajoDe(e);
    if (!a) return;
    tecla = a.tecla;
    mods = a.mods;
    capturando = false;
  }

  const accion = $derived.by((): Accion | string => {
    switch (tipo) {
      case 'sistema': return sistemaId ? { tipo, id: sistemaId } : 'Elige qué tiene que hacer.';
      case 'atajo': return tecla ? { tipo, tecla, mods } : 'Elige la tecla del atajo.';
      case 'texto': return texto ? { tipo, texto, intro } : 'Escribe el texto.';
      case 'abrir': return destino.trim() ? { tipo, destino: destino.trim() } : 'Escribe qué hay que abrir.';
      case 'tarea': return tarea ? { tipo, nombre: tarea } : 'Primero guarda alguna tarea.';
      case 'macro': return macro ? { tipo, id: macro } : 'Primero graba alguna macro.';
    }
  });

  function aceptarBoton() {
    if (typeof accion === 'string') return (errorBoton = accion);
    if (!nombre.trim()) return (errorBoton = 'Ponle un nombre.');
    const b: BotonRapido = {
      id: editando !== null && editando >= 0 ? lista[editando].id : '', nombre: nombre.trim().slice(0, 40), icono: iconoSel, color, accion,
    };
    lista = editando !== null && editando >= 0 ? lista.map((x, k) => (k === editando ? b : x)) : [...lista, b];
    cambiado = true;
    editando = null;
  }

  async function guardar() {
    guardando = true;
    error = null;
    try {
      const r = await put<{ botones: BotonRapido[] }>('/api/botones', { botones: lista });
      tienda.botones = r.botones;
      abierta = false;
      tienda.avisar('ok', 'Botones guardados');
    } catch (e) {
      error = (e as Error).message;
    } finally {
      guardando = false;
    }
  }

  async function restablecer() {
    const r = await tienda.hacer<{ botones: BotonRapido[] }>('POST', '/api/botones/restablecer', {}, 'Botones de serie');
    if (r) {
      tienda.botones = r.botones;
      abierta = false;
    }
  }

  function describir(a: Accion): string {
    switch (a.tipo) {
      case 'sistema': return tienda.catalogo.find((c) => c.id === a.id)?.nombre ?? a.id;
      case 'atajo': return nombreAtajo(a.tecla, a.mods);
      case 'texto': return `Escribe «${a.texto.slice(0, 40)}»${a.intro ? ' + Intro' : ''}`;
      case 'abrir': return `Abre ${a.destino}`;
      case 'tarea': return `Tarea «${a.nombre}»`;
      case 'macro': return `Macro «${tienda.macros.find((m) => m.id === a.id)?.nombre ?? '?'}»`;
    }
  }
</script>

<Hoja bind:abierta titulo={editando === null ? 'Botones rápidos' : editando >= 0 ? 'Editar botón' : 'Nuevo botón'}
  subtitulo={editando === null ? 'Ordénalos, cámbialos o crea los tuyos.' : undefined} ancho={560}>
  {#if editando === null}
    <ul class="lista">
      {#each lista as b, i (b.id || i)}
        {@const Icono = icono(b.icono)}
        {@const c = COLORES[b.color] ?? COLORES.cian}
        <li>
          <span class="mini" style="background: {c.fondo}; color: {c.texto}"><Icono size={17} /></span>
          <div class="texto">
            <strong>{b.nombre}</strong>
            <span class="terciario diminuto">{describir(b.accion)}</span>
          </div>
          <div class="ordenar">
            <button onclick={() => mover(i, -1)} disabled={i === 0} aria-label="Subir {b.nombre}"><ChevronUp size={16} /></button>
            <button onclick={() => mover(i, 1)} disabled={i === lista.length - 1} aria-label="Bajar {b.nombre}"><ChevronDown size={16} /></button>
          </div>
          <Boton tam="s" variante="fantasma" icono={Pencil} titulo="Editar {b.nombre}" onclick={() => abrirBoton(i)} />
          <Boton tam="s" variante="fantasma" icono={Trash} titulo="Quitar {b.nombre}" onclick={() => quitar(i)} />
        </li>
      {/each}
    </ul>
    <button class="anadir" onclick={() => abrirBoton(-1)} disabled={lista.length >= 48}><Plus size={17} /> Añadir un botón</button>
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  {:else}
    <div class="formulario">
      <div class="tipos" role="radiogroup" aria-label="Qué hace">
        {#each TIPOS as t (t.valor)}
          {@const I = t.icono}
          <button role="radio" aria-checked={tipo === t.valor} class:activo={tipo === t.valor} onclick={() => { tipo = t.valor; errorBoton = null; }}>
            <I size={16} /> {t.etiqueta}
          </button>
        {/each}
      </div>
      <p class="terciario pequeno">{TIPOS.find((t) => t.valor === tipo)?.ayuda}</p>

      {#if tipo === 'sistema'}
        {#each GRUPOS as g (g.id)}
          <div class="grupo">
            <h4>{g.titulo}</h4>
            <div class="catalogo">
              {#each tienda.catalogo.filter((c) => c.grupo === g.id) as c (c.id)}
                {@const I = icono(c.icono)}
                <button class:activo={sistemaId === c.id} onclick={() => elegirSistema(c.id)} aria-pressed={sistemaId === c.id}>
                  <I size={15} /> {c.nombre}
                </button>
              {/each}
            </div>
          </div>
        {/each}
      {:else if tipo === 'atajo'}
        <div class="atajo">
          <div class="mods">
            {#each MODS as m (m.id)}
              <button class:activo={mods.includes(m.id)} aria-pressed={mods.includes(m.id)}
                onclick={() => (mods = mods.includes(m.id) ? mods.filter((x) => x !== m.id) : [...mods, m.id])}>{m.n}</button>
            {/each}
            <span class="mas">+</span>
            <input class="letra" maxlength="1" value={tecla.length === 1 ? tecla : ''} placeholder="A" aria-label="Letra o número"
              oninput={(e) => (tecla = (e.currentTarget as HTMLInputElement).value.toLowerCase())} />
            <div class="especial">
              <Selector valor={tecla.length > 1 ? tecla : ''} opciones={ESPECIALES} alCambiar={(v) => (tecla = v)} />
            </div>
          </div>
          <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
          <button class="capturar solo-escritorio" class:activo={capturando} onclick={() => (capturando = !capturando)} onkeydown={capturar}
            onblur={() => (capturando = false)}>
            <Keyboard size={16} /> {capturando ? 'Pulsa la combinación en tu teclado…' : 'O púlsalo en tu teclado'}
          </button>
          {#if tecla}<p class="vista-atajo">{nombreAtajo(tecla, mods)}</p>{/if}
        </div>
      {:else if tipo === 'texto'}
        <textarea bind:value={texto} rows="3" maxlength="2000" placeholder="Ej.: Hola, ahora no puedo hablar. Te llamo luego."></textarea>
        <Interruptor etiqueta="Pulsar Intro al terminar" bind:activo={intro} />
      {:else if tipo === 'abrir'}
        <Campo bind:valor={destino} marcador="https://youtube.com · notepad · C:\Users\…\Documentos" maxlength={500}
          ayuda="Una dirección web, el nombre de un programa (spotify, notepad, calc…) o una carpeta del PC." />
      {:else if tipo === 'tarea'}
        {#if tienda.tareas.length}
          <Selector bind:valor={tarea} opciones={tienda.tareas.map((t) => ({ valor: t.nombre, etiqueta: t.nombre }))} />
        {:else}<p class="secundario pequeno">Aún no tienes tareas guardadas.</p>{/if}
      {:else if tipo === 'macro'}
        {#if tienda.macros.length}
          <Selector bind:valor={macro} opciones={tienda.macros.map((m) => ({ valor: m.id, etiqueta: m.nombre }))} />
        {:else}<p class="secundario pequeno">Aún no tienes macros. Grábalas en Tareas › Macros.</p>{/if}
      {/if}

      <hr class="separador" />
      <Campo etiqueta="Nombre" bind:valor={nombre} maxlength={40} marcador="Lo que se lee en el botón" />
      <div class="eleccion">
        <span class="etiqueta">Icono</span>
        <div class="iconos">
          {#each ICONOS_BOTON as n (n)}
            {@const I = icono(n)}
            <button class:activo={iconoSel === n} onclick={() => (iconoSel = n)} aria-label="Icono {n}" aria-pressed={iconoSel === n}><I size={17} /></button>
          {/each}
        </div>
      </div>
      <div class="eleccion">
        <span class="etiqueta">Color</span>
        <div class="colores">
          {#each Object.entries(COLORES) as [id, c] (id)}
            <button class:activo={color === id} style="background: {c.texto}" onclick={() => (color = id)} aria-label={c.nombre} aria-pressed={color === id}>
              {#if color === id}<Check size={14} strokeWidth={3} />{/if}
            </button>
          {/each}
        </div>
      </div>
      {#if errorBoton}<p class="error" role="alert">{errorBoton}</p>{/if}
    </div>
  {/if}

  {#snippet pie()}
    {#if editando === null}
      <Boton variante="fantasma" icono={RotateCcw} onclick={restablecer}>De serie</Boton>
      <span style="flex: 1"></span>
      <Boton variante="fantasma" onclick={() => (abierta = false)}>Cancelar</Boton>
      <Boton variante="primario" cargando={guardando} deshabilitado={!cambiado} onclick={guardar}>Guardar</Boton>
    {:else}
      <Boton variante="fantasma" icono={ArrowLeft} onclick={() => (editando = null)}>Volver</Boton>
      <Boton variante="primario" icono={Check} onclick={aceptarBoton}>{editando >= 0 ? 'Hecho' : 'Añadir'}</Boton>
    {/if}
  {/snippet}
</Hoja>

<style>
  .lista { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
  .lista li { display: flex; align-items: center; gap: 10px; padding: 6px 4px; border-radius: 12px; }
  .lista li:hover { background: var(--superficie); }
  .mini { flex: none; display: grid; place-items: center; width: 34px; height: 34px; border-radius: 11px; }
  .texto { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .texto strong { font-size: 14px; font-weight: 560; }
  .texto span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ordenar { display: flex; flex-direction: column; }
  .ordenar button { display: grid; place-items: center; width: 26px; height: 17px; border: 0; background: none; color: var(--texto-3); border-radius: 5px; }
  .ordenar button:hover:not(:disabled) { color: var(--texto); background: var(--superficie-2); }
  .ordenar button:disabled { opacity: 0.25; cursor: default; }
  .anadir {
    display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; height: 46px; margin-top: 10px;
    border: 1px dashed var(--borde-2); border-radius: 14px; background: none; color: var(--texto-2); font-weight: 540;
  }
  .anadir:hover:not(:disabled) { color: var(--acento); border-color: rgba(34, 211, 238, 0.45); }
  .formulario { display: flex; flex-direction: column; gap: 14px; }
  .tipos { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
  .tipos button, .catalogo button, .mods button {
    display: inline-flex; align-items: center; justify-content: center; gap: 7px; height: 38px; padding: 0 10px; border-radius: 11px;
    border: 1px solid var(--borde-2); background: var(--fondo-2); color: var(--texto-2); font-size: 13.5px; font-weight: 530;
  }
  .tipos button:hover, .catalogo button:hover, .mods button:hover { color: var(--texto); }
  .tipos button.activo, .catalogo button.activo, .mods button.activo {
    border-color: rgba(34, 211, 238, 0.55); background: var(--acento-suave); color: var(--texto);
  }
  .tipos button.activo :global(svg), .catalogo button.activo :global(svg) { color: var(--acento); }
  .grupo h4 { margin: 2px 0 8px; font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--texto-3); }
  .catalogo { display: flex; flex-wrap: wrap; gap: 6px; }
  .catalogo button { height: 34px; font-size: 13px; }
  .atajo { display: flex; flex-direction: column; gap: 10px; }
  .mods { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .mods button { min-width: 58px; }
  .mas { color: var(--texto-3); font-weight: 600; }
  .letra {
    width: 48px; height: 38px; text-align: center; border-radius: 11px; border: 1px solid var(--borde-2); background: var(--fondo-2);
    font-size: 16px; font-weight: 600; text-transform: uppercase;
  }
  .letra:focus { border-color: rgba(34, 211, 238, 0.55); box-shadow: var(--anillo); }
  .especial { width: 140px; }
  .capturar {
    display: flex; align-items: center; justify-content: center; gap: 8px; height: 40px; border-radius: 12px;
    border: 1px dashed var(--borde-2); background: none; color: var(--texto-2); font-size: 13.5px;
  }
  .capturar.activo { border-style: solid; border-color: var(--acento); color: var(--acento); box-shadow: var(--anillo); }
  .vista-atajo { align-self: flex-start; padding: 6px 12px; border-radius: 10px; background: var(--superficie-2); font-family: var(--mono); font-size: 13.5px; }
  textarea {
    width: 100%; padding: 12px 14px; resize: vertical; background: var(--fondo-2); border: 1px solid var(--borde-2);
    border-radius: var(--radio-s); font-size: 14.5px; line-height: 1.5;
  }
  textarea:focus { border-color: rgba(34, 211, 238, 0.55); box-shadow: var(--anillo); }
  .eleccion { display: flex; flex-direction: column; gap: 8px; }
  .etiqueta { font-weight: 520; font-size: 14px; }
  .iconos { display: grid; grid-template-columns: repeat(auto-fill, minmax(38px, 1fr)); gap: 4px; }
  .iconos button {
    display: grid; place-items: center; height: 38px; border-radius: 10px; border: 1px solid transparent; background: var(--fondo-2); color: var(--texto-2);
  }
  .iconos button:hover { color: var(--texto); }
  .iconos button.activo { border-color: rgba(34, 211, 238, 0.55); color: var(--acento); background: var(--acento-suave); }
  .colores { display: flex; gap: 10px; flex-wrap: wrap; }
  .colores button {
    display: grid; place-items: center; width: 30px; height: 30px; border-radius: 50%; border: 2px solid transparent; color: #071016;
    box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.2);
  }
  .colores button.activo { box-shadow: 0 0 0 2px var(--fondo), 0 0 0 4px rgba(255, 255, 255, 0.65); }
  .error { color: var(--error); font-size: 13.5px; margin-top: 8px; }
</style>
