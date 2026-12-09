<script lang="ts">
  import { Square, Eye, Brain, MousePointerClick, Smartphone, Laptop } from '@lucide/svelte';
  import { tienda } from '../../lib/tienda.svelte';
  import { MODOS } from '../../lib/textos';
  import { reloj } from '../../lib/formato';
  import { post } from '../../lib/api';
  import Boton from '../../lib/ui/Boton.svelte';

  const t = $derived(tienda.estado.trabajo);
  const p = $derived(tienda.estado.progreso);
  const modo = $derived(MODOS.find((m) => m.valor === t?.modo));
  const IconoModo = $derived(modo?.icono);
  const FASES = {
    mirando: { texto: 'Mirando', icono: Eye },
    pensando: { texto: 'Pensando', icono: Brain },
    actuando: { texto: 'Actuando', icono: MousePointerClick },
  } as const;
  const fase = $derived(p?.fase ? FASES[p.fase] : null);
  const IconoFase = $derived(fase?.icono);
  // origen: «pc», o «movil:Nombre» / «navegador:Nombre»
  const tipoOrigen = $derived((t?.origen ?? 'pc').split(':')[0]);
  const nombreOrigen = $derived((t?.origen ?? '').split(':').slice(1).join(':'));
  const pct = $derived(p?.paso && p?.max ? Math.min(100, Math.round((p.paso / p.max) * 100)) : 0);
  let deteniendo = $state(false);

  async function detener() {
    deteniendo = true;
    try {
      await post('/api/detener');
    } catch (e) {
      tienda.avisar('error', (e as Error).message);
    }
    setTimeout(() => (deteniendo = false), 4000);
  }
</script>

<section class="actividad" aria-live="polite">
  <div class="cabeza">
    <span class="modo">
      {#if IconoModo}<IconoModo size={15} strokeWidth={2.2} />{/if}
      {modo?.etiqueta ?? 'Tarea'}
    </span>
    {#if tipoOrigen !== 'pc'}
      <span class="origen terciario diminuto">
        {#if tipoOrigen === 'movil'}<Smartphone size={13} />{:else}<Laptop size={13} />{/if}
        pedida desde {nombreOrigen ? `«${nombreOrigen}»` : tipoOrigen === 'movil' ? 'el móvil' : 'otro navegador'}
      </span>
    {/if}
    <span class="reloj numeros">{reloj(tienda.segundosTarea)}</span>
  </div>

  <p class="instruccion">{t?.instruccion || (t?.modo === 'minecraft' ? 'Escuchando órdenes del chat de Minecraft…' : 'Trabajando…')}</p>

  <div class="progreso">
    <div class="linea">
      <span class="fase">
        <span class="anillo"></span>
        {#if IconoFase}<IconoFase size={15} />{/if}
        {fase?.texto ?? 'Preparando'}…
      </span>
      <span class="secundario pequeno numeros">
        {#if p?.total !== undefined && p.total !== 1 && !p.escuchando}
          Vuelta {p.repeticion}{p.total ? ` de ${p.total}` : ''} ·
        {/if}
        {#if p?.paso}Paso {p.paso}{p.max ? ` de ${p.max}` : ''}{/if}
      </span>
    </div>
    <div class="barra" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
      <span style="width: {Math.max(pct, p?.paso ? 3 : 0)}%"></span>
    </div>
  </div>

  {#if p?.pensamiento || p?.accion}
    <div class="detalle">
      {#if p?.pensamiento}<p class="pensamiento">«{p.pensamiento}»</p>{/if}
      {#if p?.accion}<p class="accion mono">▶ {p.accion}</p>{/if}
    </div>
  {/if}

  <Boton variante="peligro" tam="l" icono={Square} ancho cargando={deteniendo} onclick={detener}>
    {deteniendo ? 'Deteniendo…' : 'Detener'}
  </Boton>
</section>

<style>
  .actividad {
    position: relative; display: flex; flex-direction: column; gap: 18px; padding: 22px; border-radius: 24px;
    background: radial-gradient(120% 120% at 0% 0%, rgba(34, 211, 238, 0.08), transparent 55%),
      radial-gradient(120% 120% at 100% 100%, rgba(139, 92, 246, 0.08), transparent 55%), var(--superficie);
    border: 1px solid transparent; box-shadow: var(--sombra); animation: aparecer var(--suave) both;
  }
  .actividad::before {
    content: ''; position: absolute; inset: -1px; border-radius: inherit; padding: 1px; pointer-events: none;
    background: conic-gradient(from var(--angulo), rgba(34, 211, 238, 0.15), rgba(34, 211, 238, 0.95) 70deg,
      rgba(139, 92, 246, 0.95) 140deg, rgba(139, 92, 246, 0.15) 210deg, rgba(34, 211, 238, 0.15));
    -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
    mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
    -webkit-mask-composite: xor; mask-composite: exclude; animation: brillo-borde 3s linear infinite;
  }
  .cabeza { display: flex; align-items: center; gap: 12px; }
  .modo {
    display: inline-flex; align-items: center; gap: 7px; padding: 5px 11px; border-radius: 99px; font-size: 13px; font-weight: 580;
    background: var(--acento-suave); color: var(--acento);
  }
  .origen { display: inline-flex; align-items: center; gap: 5px; }
  .reloj { margin-left: auto; font-size: 15px; font-weight: 600; color: var(--texto-2); }
  .instruccion { font-size: 20px; font-weight: 560; letter-spacing: -0.015em; line-height: 1.35; overflow-wrap: anywhere; }
  .progreso { display: flex; flex-direction: column; gap: 10px; }
  .linea { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
  .fase { display: inline-flex; align-items: center; gap: 8px; font-weight: 580; font-size: 14.5px; }
  .fase :global(svg) { color: var(--acento); }
  .anillo {
    width: 16px; height: 16px; border-radius: 50%;
    background: conic-gradient(from var(--angulo), var(--acento), var(--acento-2), transparent 70%);
    -webkit-mask: radial-gradient(circle, transparent 4.5px, #000 5px); mask: radial-gradient(circle, transparent 4.5px, #000 5px);
    animation: brillo-borde 1s linear infinite;
  }
  .barra { height: 6px; border-radius: 99px; background: var(--superficie-3); overflow: hidden; }
  .barra span {
    display: block; height: 100%; border-radius: inherit; background: var(--degradado);
    box-shadow: 0 0 14px rgba(34, 211, 238, 0.7); transition: width 600ms cubic-bezier(0.2, 0.7, 0.2, 1);
  }
  .detalle {
    display: flex; flex-direction: column; gap: 8px; padding: 14px 16px; border-radius: 14px; background: rgba(0, 0, 0, 0.22);
    border: 1px solid var(--borde);
  }
  .pensamiento { color: var(--texto-2); font-style: italic; font-size: 14px; line-height: 1.45; overflow-wrap: anywhere; }
  .accion { color: var(--acento); font-size: 12.5px; overflow-wrap: anywhere; }
  @media (max-width: 760px) { .actividad { padding: 18px; } .instruccion { font-size: 18px; } }
</style>
