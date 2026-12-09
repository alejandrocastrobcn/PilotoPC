<script lang="ts">
  import { Play, Save, SlidersHorizontal, Search, Repeat, Timer, Footprints, FlaskConical, X } from '@lucide/svelte';
  import { tienda, type Modo } from '../../lib/tienda.svelte';
  import { MODOS } from '../../lib/textos';
  import { post, put } from '../../lib/api';
  import Segmentado from '../../lib/ui/Segmentado.svelte';
  import Boton from '../../lib/ui/Boton.svelte';
  import Interruptor from '../../lib/ui/Interruptor.svelte';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Campo from '../../lib/ui/Campo.svelte';
  import BotonMicro from '../../lib/ui/BotonMicro.svelte';
  import { juntar } from '../../lib/voz.svelte';

  const CLAVE = 'pilotopc.borrador';
  type Borrador = { modo: Modo; textos: Partial<Record<Modo, string>>; recientes: string[] };
  function leer(): Borrador {
    try {
      const d = JSON.parse(localStorage.getItem(CLAVE) || '{}');
      return { modo: d.modo || 'navegador', textos: d.textos || {}, recientes: Array.isArray(d.recientes) ? d.recientes : [] };
    } catch {
      return { modo: 'navegador', textos: {}, recientes: [] };
    }
  }
  const b = leer();

  let modo = $state<Modo>(b.modo);
  let textos = $state<Partial<Record<Modo, string>>>(b.textos);
  let recientes = $state<string[]>(b.recientes);
  let texto = $state(b.textos[b.modo] ?? '');
  let verOpciones = $state(false);
  let repeticiones = $state(1);
  let intervalo = $state(0);
  let maxPasos = $state<number | ''>('');
  let simular = $state(false);
  let urlInicial = $state('');
  let escuchar = $state(true);
  let enviando = $state(false);
  let buscandoLan = $state(false);
  let hojaGuardar = $state(false);
  let nombreTarea = $state('');
  let area: HTMLTextAreaElement | undefined = $state();
  let parcial = $state('');
  let dictando = $state(false);

  const info = $derived(MODOS.find((m) => m.valor === modo)!);
  const cfg = $derived(tienda.config?.valores);
  const submodo = $derived<string>(cfg?.minecraft?.submodo ?? 'bot');
  const pasosDefecto = $derived<number>(cfg?.[modo]?.max_pasos ?? 40);
  const bloqueado = $derived(tienda.ocupado || !!tienda.estado.bloqueo);

  $effect(() => {
    textos[modo] = texto;
    try {
      localStorage.setItem(CLAVE, JSON.stringify({ modo, textos, recientes }));
    } catch { /* nada */ }
  });

  $effect(() => {
    // el cuadro crece con el texto
    texto;
    if (area) {
      area.style.height = 'auto';
      area.style.height = Math.min(area.scrollHeight, 260) + 'px';
    }
  });

  function cambiarModo(m: Modo) {
    texto = textos[m] ?? '';
    area?.focus();
  }

  function datos() {
    return {
      modo, instruccion: texto.trim(), repeticiones, intervalo, simular,
      max_pasos: maxPasos === '' ? pasosDefecto : maxPasos,
      url_inicial: modo === 'navegador' ? urlInicial.trim() : '',
      ...(modo === 'minecraft' && submodo === 'bot' ? { escuchar } : {}),
    };
  }

  async function empezar() {
    if (bloqueado || enviando) return;
    const d = datos();
    if (!d.instruccion && !(modo === 'minecraft' && submodo === 'bot' && escuchar)) {
      tienda.avisar('info', 'Escribe qué quieres que haga', `Por ejemplo: «${info.ejemplo}».`);
      area?.focus();
      return;
    }
    enviando = true;
    const r = await tienda.hacer('POST', '/api/ejecutar', d);
    enviando = false;
    if (r?.ok && d.instruccion) {
      recientes = [d.instruccion, ...recientes.filter((x) => x !== d.instruccion)].slice(0, 6);
    }
  }

  async function cambiarSubmodo(v: string) {
    await tienda.hacer('PATCH', '/api/config', { minecraft: { submodo: v } });
  }

  async function buscarLan() {
    buscandoLan = true;
    try {
      const r = await post<{ ok: boolean; mundos: { host: string; puerto: number; mundo?: string }[] }>('/api/minecraft/lan');
      if (r.ok && r.mundos.length) tienda.avisar('ok', 'Mundo LAN encontrado', `«${r.mundos[0].mundo ?? 'Mundo'}» · puerto ${r.mundos[0].puerto}`);
      else tienda.avisar('aviso', 'No veo ningún mundo abierto en LAN', 'En Minecraft: Esc › Abrir en LAN, y vuelve a probar.');
    } catch (e) {
      tienda.avisar('error', (e as Error).message);
    }
    buscandoLan = false;
  }

  async function guardarTarea() {
    const nombre = nombreTarea.trim();
    if (!nombre) return;
    try {
      await put('/api/tareas', { nombre, ...datos() });
      tienda.avisar('ok', 'Tarea guardada', nombre);
      hojaGuardar = false;
      nombreTarea = '';
    } catch (e) {
      tienda.avisar('error', (e as Error).message);
    }
  }

  function teclas(e: KeyboardEvent) {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      empezar();
    }
  }
</script>

<section class="compositor" class:bloqueado>
  <div class="cabeza">
    <Segmentado opciones={MODOS.map((m) => ({ valor: m.valor, etiqueta: m.etiqueta, icono: m.icono }))} bind:valor={modo}
      alCambiar={cambiarModo} etiqueta="Modo" />
    <p class="descripcion secundario pequeno solo-escritorio">{info.descripcion}</p>
  </div>

  <div class="entrada">
    <textarea bind:this={area} bind:value={texto} rows="2" placeholder="Ej.: {info.ejemplo}" onkeydown={teclas}
      aria-label="Qué quieres que haga" maxlength="4000" disabled={bloqueado && !texto}></textarea>
    {#if texto}
      <button class="limpiar" aria-label="Borrar el texto" onclick={() => { texto = ''; area?.focus(); }}><X size={15} /></button>
    {/if}
    {#if dictando}
      <p class="dictando" aria-live="polite"><span class="punto-rojo"></span>{parcial || 'Te escucho…'}</p>
    {/if}
  </div>

  {#if modo === 'minecraft'}
    <div class="minecraft">
      <Segmentado tam="s" opciones={[{ valor: 'bot', etiqueta: 'Bot en el mundo' }, { valor: 'pantalla', etiqueta: 'Mirando la pantalla' }]}
        valor={submodo} alCambiar={cambiarSubmodo} etiqueta="Forma de jugar" />
      {#if submodo === 'bot'}
        <Boton tam="s" variante="fantasma" icono={Search} cargando={buscandoLan} onclick={buscarLan}>Buscar mundo LAN</Boton>
      {/if}
    </div>
  {/if}

  {#if verOpciones}
    <div class="opciones">
      <Campo etiqueta="Repeticiones" tipo="number" min={0} max={10000} bind:valor={repeticiones}
        ayuda={repeticiones === 0 ? 'Sin fin, hasta que pulses Detener.' : 'Usa {n} en el texto para el número de vuelta.'} />
      <Campo etiqueta="Espera entre repeticiones" tipo="number" min={0} sufijo="s" bind:valor={intervalo} />
      <Campo etiqueta="Pasos máximos" tipo="number" min={1} max={500} marcador={String(pasosDefecto)} bind:valor={maxPasos} />
      {#if modo === 'navegador'}
        <Campo etiqueta="Empezar en la página" marcador="(la elige sola)" bind:valor={urlInicial} />
      {/if}
      <div class="interruptores">
        <Interruptor etiqueta="Solo simular" ayuda="Muestra lo que haría, sin tocar nada." bind:activo={simular} />
        {#if modo === 'minecraft' && submodo === 'bot'}
          <Interruptor etiqueta="Seguir escuchando el chat" ayuda="Al terminar, obedece las órdenes del chat." bind:activo={escuchar} />
        {/if}
      </div>
    </div>
  {/if}

  <div class="pie">
    <div class="fila izquierda">
      <Boton tam="s" variante="fantasma" icono={SlidersHorizontal} onclick={() => (verOpciones = !verOpciones)}
        aria-expanded={verOpciones}>Opciones</Boton>
      {#if !verOpciones}
        <span class="chips terciario diminuto solo-escritorio">
          {#if repeticiones !== 1}<span><Repeat size={12} /> {repeticiones === 0 ? '∞' : repeticiones}×</span>{/if}
          {#if intervalo > 0}<span><Timer size={12} /> {intervalo} s</span>{/if}
          {#if maxPasos !== ''}<span><Footprints size={12} /> {maxPasos} pasos</span>{/if}
          {#if simular}<span><FlaskConical size={12} /> simulación</span>{/if}
        </span>
      {/if}
    </div>
    <div class="fila">
      <BotonMicro tam={40} alTexto={(t) => (texto = juntar(texto, t))} bind:parcial bind:escuchando={dictando} titulo="Dictar lo que quieres que haga" />
      <Boton tam="m" variante="fantasma" icono={Save} titulo="Guardar como tarea" deshabilitado={!texto.trim()}
        onclick={() => (hojaGuardar = true)} />
      <Boton tam="m" variante="primario" icono={Play} cargando={enviando} deshabilitado={bloqueado} onclick={empezar}>
        Empezar
      </Boton>
    </div>
  </div>

  {#if recientes.length && !texto}
    <div class="recientes">
      <span class="terciario diminuto">Recientes</span>
      {#each recientes as r (r)}
        <button onclick={() => { texto = r; area?.focus(); }}>{r}</button>
      {/each}
    </div>
  {/if}
  {#if tienda.estado.bloqueo}<p class="bloqueo aviso-texto pequeno">{tienda.estado.bloqueo}</p>{/if}
</section>

<Hoja bind:abierta={hojaGuardar} titulo="Guardar como tarea" subtitulo="Para repetirla con un toque desde Tareas." ancho={460}>
  <form onsubmit={(e) => { e.preventDefault(); guardarTarea(); }} class="columna">
    <Campo etiqueta="Nombre" marcador="Ej.: Tiempo de Barcelona" bind:valor={nombreTarea} autofocus maxlength={80} />
    <p class="terciario pequeno">«{texto.trim().slice(0, 140)}» · {info.etiqueta}{repeticiones !== 1 ? ` · ${repeticiones || '∞'} veces` : ''}</p>
    <div class="fila" style="justify-content: flex-end">
      <Boton variante="fantasma" onclick={() => (hojaGuardar = false)}>Cancelar</Boton>
      <Boton variante="primario" tipo="submit" icono={Save} deshabilitado={!nombreTarea.trim()}>Guardar</Boton>
    </div>
  </form>
</Hoja>

<style>
  .compositor {
    display: flex; flex-direction: column; gap: 16px; padding: 18px; background: var(--superficie);
    border: 1px solid var(--borde); border-radius: 24px; box-shadow: var(--sombra);
    transition: border-color var(--suave), box-shadow var(--suave), opacity var(--suave);
  }
  .compositor:focus-within { border-color: rgba(34, 211, 238, 0.3); box-shadow: var(--sombra), 0 0 0 4px rgba(34, 211, 238, 0.06); }
  .bloqueado { opacity: 0.7; }
  .cabeza { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
  .descripcion { flex: 1; min-width: 200px; }
  .entrada { position: relative; }
  textarea {
    display: block; width: 100%; min-height: 64px; resize: none; padding: 4px 36px 4px 4px; border: 0; background: none;
    font-size: 19px; line-height: 1.45; letter-spacing: -0.012em; color: var(--texto);
  }
  textarea::placeholder { color: var(--texto-3); }
  textarea:focus-visible { box-shadow: none; }
  .limpiar {
    position: absolute; top: 4px; right: 0; display: grid; place-items: center; width: 28px; height: 28px; border: 0;
    border-radius: 8px; background: var(--superficie-2); color: var(--texto-3);
  }
  .limpiar:hover { color: var(--texto); }
  .dictando { display: flex; align-items: center; gap: 8px; margin-top: 6px; color: var(--texto-2); font-size: 14px; font-style: italic; }
  .punto-rojo { flex: none; width: 8px; height: 8px; border-radius: 50%; background: #ef4444; animation: latido 1s ease-in-out infinite; }
  .minecraft { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .opciones {
    display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 16px; padding: 16px;
    background: var(--fondo-2); border: 1px solid var(--borde); border-radius: 16px; animation: aparecer var(--suave);
  }
  .interruptores { grid-column: 1 / -1; display: flex; flex-direction: column; gap: 4px; }
  .pie { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .izquierda { min-width: 0; }
  .chips { display: flex; gap: 10px; }
  .chips span { display: inline-flex; align-items: center; gap: 4px; }
  .recientes { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding-top: 2px; }
  .recientes button {
    max-width: 100%; padding: 6px 12px; border-radius: 99px; border: 1px solid var(--borde); background: var(--fondo-2);
    color: var(--texto-2); font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .recientes button:hover { color: var(--texto); border-color: var(--borde-2); }
  .bloqueo { color: var(--aviso); }
  @media (max-width: 760px) {
    .compositor { padding: 16px; border-radius: 22px; gap: 14px; }
    .cabeza :global(.segmentado) { width: 100%; display: grid; }
    textarea { font-size: 17.5px; }
  }
</style>
