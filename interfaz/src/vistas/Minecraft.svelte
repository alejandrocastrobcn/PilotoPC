<script lang="ts">
  import { onMount } from 'svelte';
  import {
    Play, Square, Pause, Flag, Swords, Shield, Scale, Sparkles, Send, Heart, Drumstick, Bed, Trophy, Skull, Crosshair,
    Copy, ExternalLink, TriangleAlert, Trash2, Server, User, LoaderCircle,
  } from '@lucide/svelte';
  import { tienda, type EventoJugador } from '../lib/tienda.svelte';
  import { duracion, haceCuanto } from '../lib/formato';
  import Boton from '../lib/ui/Boton.svelte';
  import Punto from '../lib/ui/Punto.svelte';
  import Segmentado from '../lib/ui/Segmentado.svelte';
  import Selector from '../lib/ui/Selector.svelte';
  import Campo from '../lib/ui/Campo.svelte';
  import Interruptor from '../lib/ui/Interruptor.svelte';
  import Hoja from '../lib/ui/Hoja.svelte';

  onMount(() => {
    tienda.cargarJugador().catch(() => {});
    if (!tienda.config) tienda.cargarConfig().catch(() => {});
  });

  const j = $derived(tienda.jugador);
  const bot = $derived(j?.bot ?? null);
  const cfg = $derived((tienda.config?.valores?.jugador ?? {}) as Record<string, any>);
  const activo = $derived(!!j?.activo);
  const publico = $derived(cfg.servidor === 'hypixel' || cfg.servidor === 'universocraft');

  const FASES: Record<string, string> = {
    apagado: 'Apagado', instalando: 'Preparando el bot (solo la primera vez)…', arrancando: 'Arrancando…',
    conectando: 'Entrando al servidor…', jugando: 'Jugando', parando: 'Parando…', error: 'No ha podido seguir',
  };
  const estadoPunto = $derived(!j || j.fase === 'apagado' ? 'apagado' : j.fase === 'error' ? 'error' : j.fase === 'jugando' ? 'ok' : 'aviso');
  const titular = $derived.by(() => {
    if (!j) return 'Cargando…';
    if (j.fase !== 'jugando') return FASES[j.fase] ?? j.fase;
    if (bot?.pausado) return 'En pausa (en el lobby)';
    return bot?.accion ? bot.accion.charAt(0).toUpperCase() + bot.accion.slice(1) : 'Jugando';
  });

  const ESTILOS = [
    { valor: 'adaptativo', etiqueta: 'Adaptativo', icono: Sparkles },
    { valor: 'agresivo', etiqueta: 'Agresivo', icono: Swords },
    { valor: 'equilibrado', etiqueta: 'Equilibrado', icono: Scale },
    { valor: 'defensivo', etiqueta: 'Defensivo', icono: Shield },
  ];
  const AYUDA_ESTILO: Record<string, string> = {
    adaptativo: 'Prueba los tres y juega más con el que más gana en cada servidor y modalidad.',
    agresivo: 'Tapa la cama rápido y va pronto a por las camas de los demás.',
    equilibrado: 'Defiende bien, se equipa y ataca cuando está preparado.',
    defensivo: 'Dos capas de defensa, se queda cerca de casa y ataca tarde.',
  };
  const PUENTES = [
    { valor: 'auto', etiqueta: 'Según el estilo' }, { valor: 'god', etiqueta: 'Godbridge (rápido)' },
    { valor: 'rapido', etiqueta: 'De espaldas, rápido' }, { valor: 'seguro', etiqueta: 'De espaldas, agachado (seguro)' },
  ];
  const MODALIDADES = [
    { valor: 'solo', etiqueta: 'Solo' }, { valor: 'dobles', etiqueta: 'Dobles' },
    { valor: 'trios', etiqueta: 'Tríos' }, { valor: 'cuartetos', etiqueta: 'Cuartetos' },
  ];
  const SERVIDORES = [
    { valor: 'propio', etiqueta: 'Mi servidor' }, { valor: 'hypixel', etiqueta: 'Hypixel' }, { valor: 'universocraft', etiqueta: 'Universocraft' },
  ];
  const NOMBRES: Record<string, string> = {
    wool: 'Lana', iron_ingot: 'Hierro', gold_ingot: 'Oro', diamond: 'Diamantes', emerald: 'Esmeraldas', end_stone: 'Piedra del End',
    golden_apple: 'Manzanas de oro', ender_pearl: 'Perlas', arrow: 'Flechas', bow: 'Arco', shears: 'Tijeras', tnt: 'TNT',
    stone_sword: 'Espada de piedra', iron_sword: 'Espada de hierro', diamond_sword: 'Espada de diamante', wooden_sword: 'Espada de madera',
    stained_hardened_clay: 'Arcilla', planks: 'Madera', obsidian: 'Obsidiana', snowball: 'Bolas de nieve', fire_charge: 'Bolas de fuego',
    wooden_pickaxe: 'Pico', stone_pickaxe: 'Pico', iron_pickaxe: 'Pico', diamond_pickaxe: 'Pico',
  };
  const COLORES: Record<string, string> = {
    red: 'rojo', blue: 'azul', green: 'verde', yellow: 'amarillo', aqua: 'celeste', white: 'blanco', pink: 'rosa', gray: 'gris', grey: 'gris',
  };
  const nombre = (x: string | null | undefined) => (x ? NOMBRES[x] ?? x.replace(/_/g, ' ') : 'nada');

  // ---------------------------------------------------------------- ajustes ----
  let errores = $state<Record<string, string | null>>({});
  async function poner(clave: string, valor: unknown, enVivo = false) {
    errores[clave] = await tienda.cambiarAjuste('jugador', clave, valor);
    if (enVivo && activo && !errores[clave]) await tienda.hacer('POST', '/api/jugador/en_vivo', { [clave]: valor });
  }

  // ---------------------------------------------------------------- mandos ----
  let ocupado = $state('');
  async function mando(que: string, ruta: string, cuerpo: unknown = {}, exito?: string) {
    ocupado = que;
    await tienda.hacer('POST', ruta, cuerpo, exito);
    ocupado = '';
  }
  const empezar = () => mando('empezar', '/api/jugador/empezar');
  const pararYa = () => mando('parar', '/api/jugador/parar', { ya: true });
  const pararLuego = () => mando('luego', '/api/jugador/parar', { ya: false }, 'Parará al acabar esta partida');
  const pausar = () => mando('pausa', '/api/jugador/pausa', { pausa: !bot?.pausado }, bot?.pausado ? 'Sigue jugando' : 'Se queda en el lobby al acabar');

  let mensaje = $state('');
  async function decir() {
    const t = mensaje.trim();
    if (!t) return;
    mensaje = '';
    await tienda.hacer('POST', '/api/jugador/decir', { texto: t });
  }

  async function copiarCodigo() {
    try {
      await navigator.clipboard.writeText(j?.codigo_ms?.codigo ?? '');
      tienda.avisar('ok', 'Código copiado');
    } catch { /* sin permiso */ }
  }

  let borrar = $state(false);

  // ------------------------------------------------------------ lo que pasa ----
  const VISIBLES = new Set(['log', 'muerte', 'expulsado', 'partida_fin', 'partida_empieza']);
  function texto(e: EventoJugador): string {
    switch (e.tipo) {
      case 'partida_fin': return `Partida terminada: ${e.resultado} · ${e.stats?.kills ?? 0} kills, ${e.stats?.finales ?? 0} finales, ${e.stats?.camas ?? 0} camas`;
      case 'partida_empieza': return `Empieza una partida de ${e.juego === 'skywars' ? 'Skywars' : 'Bedwars'} (${e.modalidad})`;
      case 'conectado': return `Dentro de ${e.servidor} · Minecraft ${e.version}`;
      case 'expulsado': return `Le han echado (${e.motivo}): ${e.texto}`;
      default: return e.texto ?? e.tipo;
    }
  }
  function clase(e: EventoJugador): string {
    if (e.tipo === 'partida_fin') return e.resultado === 'victoria' ? 'bien' : 'mal';
    if (e.tipo === 'expulsado') return 'mal';
    if (e.tipo === 'muerte') return e.yo ? 'mal' : e.por_mi ? 'bien' : '';
    if (/^Romper cama: ROTA|victoria/i.test(e.texto ?? '')) return 'bien';
    return '';
  }
  const feed = $derived(tienda.jugadorEventos.filter((e) => VISIBLES.has(e.tipo) && !/^DIAG|^Fase:/.test(e.texto ?? '')).slice(-120).reverse());
  const hora = (t: number) => new Date(t).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit', second: '2-digit' });

  // ------------------------------------------------------------ estadísticas ----
  const st = $derived(j?.stats);
  const pct = (a: number, b: number) => (b ? Math.round((a / b) * 100) : 0);
  const inventario = $derived(Object.entries(bot?.inventario ?? {}).sort((a, b) => b[1] - a[1]).slice(0, 8));
</script>

<div class="mc">
  <header>
    <div>
      <p class="secundario pequeno">Modo Jugador · versión de prueba</p>
      <h1>Minecraft</h1>
    </div>
    <span class="pildora"><Punto estado={estadoPunto} latido={!!j && ['instalando', 'arrancando', 'conectando', 'parando'].includes(j.fase)} />
      {j ? (j.fase === 'jugando' ? `En ${j.servidor}` : FASES[j.fase]) : '…'}</span>
  </header>

  {#if j?.codigo_ms}
    <section class="aviso ms">
      <User size={18} />
      <div class="texto">
        <strong>Inicia sesión con la cuenta del bot</strong>
        <span class="secundario pequeno">Abre <a href={j.codigo_ms.url} target="_blank" rel="noopener">{j.codigo_ms.url} <ExternalLink size={12} /></a>,
          entra con la cuenta de Microsoft <b>del bot</b> (no la tuya) y escribe este código:</span>
        <button class="codigo numeros" onclick={copiarCodigo} title="Copiar">{j.codigo_ms.codigo} <Copy size={15} /></button>
      </div>
    </section>
  {/if}

  {#if j?.fase === 'error' && j.error}
    <section class="aviso error">
      <TriangleAlert size={18} />
      <div class="texto"><strong>El bot no ha podido seguir</strong><span class="secundario pequeno">{j.error}</span></div>
    </section>
  {/if}

  <div class="rejilla">
    <div class="columna">
      <!-- ============================== el bot ============================== -->
      <section class="tarjeta">
        <div class="cabeza"><h3>El bot</h3>{#if activo && j?.inicio}<span class="terciario diminuto">desde {haceCuanto(j.inicio)}</span>{/if}</div>
        {#if activo}
          <div class="ahora">
            {#if j?.fase !== 'jugando'}<LoaderCircle size={18} class="gira" />{/if}
            <strong>{titular}</strong>
          </div>
          {#if bot}
            <div class="datos">
              <span><User size={14} /> {bot.usuario ?? cfg.usuario}</span>
              {#if bot.version}<span><Server size={14} /> {bot.version}</span>{/if}
              {#if bot.estilo}<span><Sparkles size={14} /> {bot.estilo}{j?.estilo_partida && cfg.estilo === 'adaptativo' ? ' (adaptativo)' : ''}</span>{/if}
              {#if bot.equipo}<span class="equipo" style="--c: {bot.equipo}">equipo {COLORES[bot.equipo] ?? bot.equipo}</span>{/if}
              <span>{bot.partidas} {bot.partidas === 1 ? 'partida' : 'partidas'}</span>
            </div>
            {#if bot.salud != null && bot.conectado}
              <div class="barras">
                <div class="barra vida" title="Vida"><Heart size={14} /><span><i style="width: {(bot.salud / 20) * 100}%"></i></span><b class="numeros">{bot.salud}</b></div>
                <div class="barra comida" title="Comida"><Drumstick size={14} /><span><i style="width: {((bot.comida ?? 0) / 20) * 100}%"></i></span><b class="numeros">{bot.comida}</b></div>
              </div>
            {/if}
            {#if bot.fase_juego === 'partida' || bot.fase_juego === 'muerto'}
              <div class="marcador">
                <span title="Kills"><Crosshair size={14} /> {bot.stats?.kills ?? 0}</span>
                <span title="Muertes finales"><Trophy size={14} /> {bot.stats?.finales ?? 0}</span>
                <span title="Camas rotas"><Bed size={14} /> {bot.stats?.camas ?? 0}</span>
                <span title="Muertes"><Skull size={14} /> {bot.stats?.muertes ?? 0}</span>
                {#if bot.cama_viva != null}<span class:mal={!bot.cama_viva}>{bot.cama_viva ? 'Cama viva' : 'Sin cama'}</span>{/if}
                {#if bot.segundos}<span class="terciario">{duracion(bot.segundos)}</span>{/if}
              </div>
            {/if}
            {#if inventario.length && bot.conectado}
              <div class="chips">
                <span class="chip mano">En la mano: {nombre(bot.en_mano)}</span>
                {#each inventario as [k, n] (k)}<span class="chip">{nombre(k)} <b class="numeros">{n}</b></span>{/each}
              </div>
            {/if}
          {/if}
          <div class="botones">
            <Boton variante="secundario" icono={Pause} cargando={ocupado === 'pausa'} deshabilitado={j?.fase !== 'jugando'} onclick={pausar}>
              {bot?.pausado ? 'Seguir jugando' : 'Pausa'}</Boton>
            <Boton variante="secundario" icono={Flag} cargando={ocupado === 'luego'} deshabilitado={j?.fase !== 'jugando' || bot?.parar_tras_partida}
              onclick={pararLuego}>{bot?.parar_tras_partida ? 'Para al acabar' : 'Parar al acabar la partida'}</Boton>
            <Boton variante="peligro-suave" icono={Square} cargando={ocupado === 'parar'} onclick={pararYa}>Parar ya</Boton>
          </div>
        {:else}
          <!-- ajustes de conexión (con el bot parado) -->
          <div class="form">
            <div class="fila-campo">
              <span class="etiqueta">Servidor</span>
              <Segmentado opciones={SERVIDORES} valor={cfg.servidor ?? 'propio'} ancho alCambiar={(v) => poner('servidor', v)} etiqueta="Servidor" />
            </div>
            {#if publico}
              <p class="nota"><TriangleAlert size={14} /> {cfg.servidor === 'hypixel' ? 'Hypixel' : 'Universocraft'} no permite bots.
                Usa una <b>cuenta aparte</b>, nunca la tuya: se la pueden banear. Si pasa, el bot se para y te avisa.</p>
            {/if}
            {#if (cfg.servidor ?? 'propio') === 'propio'}
              <div class="dos">
                <Campo etiqueta="Dirección" valor={cfg.host ?? ''} marcador="localhost" alConfirmar={(v) => poner('host', v.trim())} error={errores.host} />
                <Campo etiqueta="Puerto" tipo="number" valor={cfg.puerto ?? 25565} min={1} max={65535} alConfirmar={(v) => poner('puerto', Number(v))} error={errores.puerto} />
              </div>
              <Campo etiqueta="Versión" valor={cfg.version ?? 'auto'} ayuda="«auto» la detecta sola. Está afinado para la 1.8.8." alConfirmar={(v) => poner('version', v.trim() || 'auto')} />
            {/if}
            <div class="dos">
              <Campo etiqueta="Nombre del bot" valor={cfg.usuario ?? ''} maxlength={16} alConfirmar={(v) => poner('usuario', v.trim())} error={errores.usuario}
                ayuda={cfg.servidor === 'hypixel' || cfg.auth === 'microsoft' ? 'El de su cuenta de Microsoft.' : 'De 3 a 16 letras, números o _.'} />
              {#if cfg.servidor !== 'hypixel'}
                <Selector etiqueta="Cuenta" valor={cfg.auth ?? 'offline'} alCambiar={(v) => poner('auth', v)}
                  opciones={[{ valor: 'offline', etiqueta: 'No premium' }, { valor: 'microsoft', etiqueta: 'Microsoft (premium)' }]} />
              {:else}
                <div class="campo-fijo"><span class="etiqueta">Cuenta</span><span>Microsoft (premium)</span></div>
              {/if}
            </div>
            <div class="dos">
              <Campo etiqueta="Tu nombre en el juego" valor={cfg.dueno ?? ''} marcador="(opcional)" alConfirmar={(v) => poner('dueno', v.trim())}
                ayuda="Le podrás dar órdenes por el chat («defiende», «ataca rojo», «ven») y meterlo en tu party." />
              <Campo etiqueta="Partidas" tipo="number" valor={cfg.partidas ?? 0} min={0} max={1000} alConfirmar={(v) => poner('partidas', Number(v) || 0)}
                ayuda="0 = sin parar." />
            </div>
            <Interruptor activo={!!cfg.party} etiqueta="Jugar contigo en party" deshabilitado={!cfg.dueno}
              ayuda="Espera en el lobby a que le invites a tu party, en vez de entrar solo." alCambiar={(v) => poner('party', v)} />
          </div>
          <div class="botones">
            <Boton variante="primario" tam="l" icono={Play} cargando={ocupado === 'empezar'} onclick={empezar}>Empezar a jugar</Boton>
          </div>
        {/if}
      </section>

      <!-- ============================== cómo juega ============================== -->
      <section class="tarjeta">
        <div class="cabeza"><h3>Cómo juega</h3><span class="terciario diminuto">{activo ? 'Se aplica al momento' : 'Bedwars'}</span></div>
        <div class="estilos" role="radiogroup" aria-label="Estilo">
          {#each ESTILOS as e (e.valor)}
            {@const Icono = e.icono}
            <button role="radio" aria-checked={(cfg.estilo ?? 'adaptativo') === e.valor} class:activo={(cfg.estilo ?? 'adaptativo') === e.valor}
              onclick={() => poner('estilo', e.valor, true)}><Icono size={16} /> {e.etiqueta}</button>
          {/each}
        </div>
        <p class="secundario pequeno">{AYUDA_ESTILO[cfg.estilo ?? 'adaptativo']}</p>
        <div class="dos">
          <Selector etiqueta="Puentes" valor={cfg.puente ?? 'auto'} opciones={PUENTES} alCambiar={(v) => poner('puente', v, true)} />
          <Selector etiqueta="Modalidad" valor={cfg.modalidad ?? 'solo'} opciones={MODALIDADES} alCambiar={(v) => poner('modalidad', v, true)}
            ayuda={cfg.modalidad !== 'solo' ? 'Con compañeros todavía está en pruebas.' : undefined} />
        </div>
      </section>

      {#if activo}
        <section class="tarjeta">
          <div class="cabeza"><h3>Chat del juego</h3></div>
          <form class="chat" onsubmit={(e) => { e.preventDefault(); decir(); }}>
            <input bind:value={mensaje} maxlength="100" placeholder="Escribe algo para que lo diga el bot…" disabled={j?.fase !== 'jugando'} />
            <Boton tipo="submit" variante="primario" icono={Send} deshabilitado={!mensaje.trim() || j?.fase !== 'jugando'} titulo="Enviar">Enviar</Boton>
          </form>
        </section>
      {/if}
    </div>

    <div class="columna">
      <!-- ============================== estadísticas ============================== -->
      <section class="tarjeta">
        <div class="cabeza">
          <h3>Estadísticas</h3>
          {#if st?.partidas}<button class="icono-boton" onclick={() => (borrar = true)} title="Borrar estadísticas"><Trash2 size={15} /></button>{/if}
        </div>
        {#if st?.partidas}
          <div class="numeros-grandes">
            <div><b class="numeros">{st.partidas}</b><span>partidas</span></div>
            <div><b class="numeros">{pct(st.victorias, st.partidas)} %</b><span>victorias</span></div>
            <div><b class="numeros">{st.kills}</b><span>kills</span></div>
            <div><b class="numeros">{st.finales}</b><span>finales</span></div>
            <div><b class="numeros">{st.camas}</b><span>camas</span></div>
            <div><b class="numeros">{st.muertes}</b><span>muertes</span></div>
          </div>
          {#if Object.keys(j?.estilos ?? {}).length}
            <div class="aprende">
              <span class="terciario diminuto">Lo que ha aprendido aquí (victorias por estilo)</span>
              {#each Object.entries(j?.estilos ?? {}) as [e, [g, n]] (e)}
                <div class="fila-estilo"><span>{e}</span><span class="barrita"><i style="width: {pct(g, n)}%"></i></span><b class="numeros">{g}/{n}</b></div>
              {/each}
            </div>
          {/if}
          {#if j?.ultimas?.length}
            <ul class="ultimas">
              {#each [...(j?.ultimas ?? [])].reverse().slice(0, 6) as u, i (u.ts + ':' + i)}
                <li class:bien={u.resultado === 'victoria'} class:mal={u.resultado === 'derrota'}>
                  <span class="res">{u.resultado === 'victoria' ? 'Victoria' : u.resultado === 'derrota' ? 'Derrota' : u.resultado}</span>
                  <span class="terciario diminuto">{u.estilo ?? ''} · {u.kills} k · {u.finales} f · {u.camas} c · {duracion(u.duracion ?? 0)}</span>
                  <span class="terciario diminuto">{haceCuanto(u.ts)}</span>
                </li>
              {/each}
            </ul>
          {/if}
        {:else}
          <p class="terciario pequeno">Aquí verás sus victorias, kills y camas rotas, y qué estilo le va mejor.</p>
        {/if}
      </section>

      <!-- ============================== lo que pasa ============================== -->
      <section class="tarjeta feed">
        <div class="cabeza"><h3>Lo que pasa</h3></div>
        {#if feed.length}
          <ul>
            {#each feed as e (e.t + ':' + e.id)}
              <li class={clase(e)}><span class="t terciario numeros">{hora(e.t)}</span><span>{texto(e)}</span></li>
            {/each}
          </ul>
        {:else}
          <p class="terciario pequeno">Cuando empiece a jugar, aquí irá contando lo que hace.</p>
        {/if}
      </section>
    </div>
  </div>
</div>

<Hoja bind:abierta={borrar} titulo="¿Borrar las estadísticas?" subtitulo="También olvida qué estilo le iba mejor en cada servidor." ancho={420}>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (borrar = false)}>Cancelar</Boton>
    <Boton variante="peligro" onclick={async () => { borrar = false; await tienda.hacer('DELETE', '/api/jugador/estadisticas', undefined, 'Estadísticas borradas'); }}>Borrar</Boton>
  {/snippet}
</Hoja>

<style>
  .mc { display: flex; flex-direction: column; gap: 18px; max-width: 1240px; margin: 0 auto; }
  header { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding-top: 6px; }
  .pildora {
    flex: none; white-space: nowrap; display: inline-flex; align-items: center; gap: 8px; padding: 7px 12px; border-radius: 99px; font-size: 13px; font-weight: 560;
    background: var(--superficie); border: 1px solid var(--borde);
  }
  .estilos { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; padding: 4px; border-radius: 14px; background: var(--superficie-2); border: 1px solid var(--borde); }
  .estilos button {
    display: inline-flex; align-items: center; justify-content: center; gap: 7px; height: 38px; border: 0; border-radius: 10px;
    background: none; color: var(--texto-2); font: inherit; font-size: 14px; font-weight: 560; transition: background var(--rapido), color var(--rapido);
  }
  .estilos button:hover { color: var(--texto); }
  .estilos button.activo { background: var(--superficie-3); color: var(--texto); box-shadow: var(--sombra); }
  .estilos button.activo :global(svg) { color: var(--acento); }
  @media (max-width: 620px) { .estilos { grid-template-columns: 1fr 1fr; } }
  @media (max-width: 760px) { header h1 { font-size: 28px; } }
  .rejilla { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: 18px; align-items: start; }
  .columna { display: flex; flex-direction: column; gap: 18px; min-width: 0; }
  @media (max-width: 1000px) { .rejilla { grid-template-columns: minmax(0, 1fr); } }

  .tarjeta {
    display: flex; flex-direction: column; gap: 12px; padding: 16px; border-radius: var(--radio-l);
    background: var(--superficie); border: 1px solid var(--borde); box-shadow: var(--sombra);
  }
  .cabeza { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .aviso {
    display: flex; align-items: flex-start; gap: 14px; padding: 14px 18px; border-radius: var(--radio);
    background: var(--superficie); border: 1px solid var(--borde); animation: aparecer var(--suave) both;
  }
  .aviso > :global(svg) { flex: none; margin-top: 2px; color: var(--acento); }
  .aviso .texto { flex: 1; display: flex; flex-direction: column; gap: 6px; }
  .aviso.error { border-color: rgba(248, 113, 113, 0.25); background: linear-gradient(90deg, var(--error-suave), transparent 60%), var(--superficie); }
  .aviso.error > :global(svg) { color: var(--error); }
  .aviso.ms { border-color: rgba(34, 211, 238, 0.3); background: linear-gradient(90deg, var(--acento-suave), transparent 70%), var(--superficie); }
  .codigo {
    align-self: flex-start; display: inline-flex; align-items: center; gap: 10px; padding: 8px 14px; border-radius: 12px; border: 1px solid var(--borde-2);
    background: var(--superficie-2); color: var(--texto); font: 700 22px var(--mono); letter-spacing: 0.12em;
  }

  .ahora { display: flex; align-items: center; gap: 10px; font-size: 17px; }
  .ahora :global(.gira) { animation: girar 1s linear infinite; color: var(--acento); }
  @keyframes girar { to { transform: rotate(360deg); } }
  .datos { display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: 13px; color: var(--texto-2); }
  .datos span { display: inline-flex; align-items: center; gap: 5px; }
  .equipo::before { content: ''; width: 10px; height: 10px; border-radius: 3px; background: var(--c); border: 1px solid var(--borde-2); }
  .barras { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .barra { display: flex; align-items: center; gap: 8px; font-size: 13px; }
  .barra span { flex: 1; height: 8px; border-radius: 99px; background: var(--superficie-3); overflow: hidden; }
  .barra i { display: block; height: 100%; border-radius: inherit; transition: width 400ms; }
  .vida :global(svg), .vida b { color: #f87171; }
  .vida i { background: linear-gradient(90deg, #ef4444, #f87171); }
  .comida :global(svg), .comida b { color: #f59e0b; }
  .comida i { background: linear-gradient(90deg, #d97706, #fbbf24); }
  .barra b { min-width: 20px; text-align: right; }
  .marcador { display: flex; flex-wrap: wrap; gap: 8px; }
  .marcador span {
    display: inline-flex; align-items: center; gap: 5px; padding: 5px 10px; border-radius: 99px; font-size: 13px; font-weight: 560;
    background: var(--superficie-2);
  }
  .marcador span.mal { color: var(--error); background: var(--error-suave); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .chip { padding: 4px 9px; border-radius: 8px; font-size: 12px; background: var(--superficie-2); color: var(--texto-2); }
  .chip b { color: var(--texto); margin-left: 3px; }
  .chip.mano { background: var(--acento-suave); color: var(--acento); }
  .botones { display: flex; flex-wrap: wrap; gap: 8px; }

  .form { display: flex; flex-direction: column; gap: 12px; }
  .fila-campo { display: flex; flex-direction: column; gap: 6px; }
  .etiqueta { font-size: 13px; font-weight: 560; color: var(--texto-2); }
  .dos { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; align-items: start; }
  @media (max-width: 560px) { .dos { grid-template-columns: 1fr; } }
  .campo-fijo { display: flex; flex-direction: column; gap: 8px; font-size: 14px; }
  .nota {
    display: flex; gap: 8px; align-items: flex-start; margin: 0; padding: 10px 12px; border-radius: 12px; font-size: 13px; line-height: 1.45;
    background: var(--aviso-suave); color: var(--texto-2);
  }
  .nota :global(svg) { flex: none; margin-top: 2px; color: var(--aviso); }

  .chat { display: flex; gap: 8px; }
  .chat input {
    flex: 1; min-width: 0; height: 42px; padding: 0 14px; border-radius: 12px; border: 1px solid var(--borde-2);
    background: var(--superficie-2); color: var(--texto); font: inherit;
  }

  .icono-boton { display: grid; place-items: center; width: 30px; height: 30px; border: 0; border-radius: 9px; background: none; color: var(--texto-3); }
  .icono-boton:hover { background: var(--superficie-2); color: var(--error); }
  .numeros-grandes { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .numeros-grandes div { display: flex; flex-direction: column; gap: 2px; padding: 10px 12px; border-radius: 12px; background: var(--superficie-2); }
  .numeros-grandes b { font-size: 20px; }
  .numeros-grandes span { font-size: 12px; color: var(--texto-3); }
  .aprende { display: flex; flex-direction: column; gap: 6px; }
  .fila-estilo { display: grid; grid-template-columns: 90px 1fr 44px; align-items: center; gap: 10px; font-size: 13px; text-transform: capitalize; }
  .barrita { height: 6px; border-radius: 99px; background: var(--superficie-3); overflow: hidden; }
  .barrita i { display: block; height: 100%; background: var(--degradado); }
  .fila-estilo b { text-align: right; }
  .ultimas { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
  .ultimas li { display: grid; grid-template-columns: 80px 1fr auto; gap: 8px; align-items: center; padding: 6px 8px; border-radius: 10px; background: var(--superficie-2); }
  .ultimas .res { font-weight: 600; font-size: 13px; }
  .ultimas li.bien .res { color: var(--ok); }
  .ultimas li.mal .res { color: var(--error); }

  .feed ul { list-style: none; margin: 0; padding: 0; max-height: 420px; overflow: auto; display: flex; flex-direction: column; gap: 2px; }
  .feed li { display: flex; gap: 10px; padding: 5px 6px; border-radius: 8px; font-size: 13px; line-height: 1.4; }
  .feed li .t { flex: none; font-size: 12px; padding-top: 1px; }
  .feed li.bien { background: var(--ok-suave); }
  .feed li.mal { background: var(--error-suave); }
</style>
