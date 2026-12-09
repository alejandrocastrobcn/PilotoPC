<script lang="ts">
  import { Keyboard, LayoutGrid, Type, ChevronDown } from '@lucide/svelte';
  import { FILA, GRUPOS, type Mod, type TeclaBarra } from '../../lib/pantalla/teclas';

  let { pegados, tactil, tecladoAbierto, alTecla, alMod, alTecladoMovil, alEscribir }: {
    pegados: Partial<Record<Mod, 'una' | 'fija'>>;
    tactil: boolean;
    tecladoAbierto: boolean;
    alTecla: (t: TeclaBarra) => void;
    alMod: (m: Mod) => void;
    alTecladoMovil: () => void;
    alEscribir: () => void;
  } = $props();

  let panel = $state(false);
  const REPITE = new Set(['left', 'up', 'down', 'right', 'delete']);
  let repetidor: ReturnType<typeof setTimeout> | null = null;
  let repetida = false;

  // que tocar la barra no le quite el foco al teclado del móvil (ni a la pantalla en el PC)
  const sinFoco = (e: Event) => e.preventDefault();

  function empezar(t: TeclaBarra) {
    repetida = false;
    if (!t.tecla || !REPITE.has(t.tecla)) return;
    parar();
    repetidor = setTimeout(function otra() {
      repetida = true;
      alTecla(t);
      repetidor = setTimeout(otra, 55);
    }, 420);
  }
  function parar() {
    if (repetidor) clearTimeout(repetidor);
    repetidor = null;
  }
  function pulsar(t: TeclaBarra) {
    parar();
    if (repetida) {
      repetida = false;
      return;
    }
    if (t.mod) alMod(t.mod);
    else alTecla(t);
  }
  function delPanel(t: TeclaBarra) {
    alTecla(t);
  }
</script>

<div class="barra-teclas" role="toolbar" aria-label="Teclas especiales">
  {#if panel}
    <div class="panel" role="presentation" onpointerdown={sinFoco}>
      {#each GRUPOS as g (g.titulo)}
        <section>
          <h3>{g.titulo}</h3>
          <div class="rejilla" class:compacta={g.titulo === 'Teclas'}>
            {#each g.teclas as t (t.id)}
              <button class="atajo" title={t.titulo} onclick={() => delPanel(t)}>
                <span>{t.etiqueta}</span>
                {#if t.titulo && t.mods}<small>{t.titulo}</small>{/if}
              </button>
            {/each}
          </div>
        </section>
      {/each}
    </div>
  {/if}
  <div class="fila" role="presentation" onpointerdown={sinFoco}>
    {#if tactil}
      <button class="tecla icono" class:activa={tecladoAbierto} onclick={alTecladoMovil}
        aria-label={tecladoAbierto ? 'Esconder el teclado del móvil' : 'Sacar el teclado del móvil'} title="Teclado del móvil">
        <Keyboard size={18} />
      </button>
    {/if}
    <div class="desliza">
      {#each FILA as t (t.id)}
        {@const estado = t.mod ? pegados[t.mod] : undefined}
        <button
          class="tecla" class:mod={!!t.mod} class:una={estado === 'una'} class:fija={estado === 'fija'}
          title={t.titulo} aria-label={t.titulo ?? t.etiqueta} aria-pressed={t.mod ? !!estado : undefined}
          onpointerdown={() => empezar(t)} onpointerup={parar} onpointercancel={parar} onpointerleave={parar}
          onclick={() => pulsar(t)}
        >
          {t.etiqueta}
          {#if estado === 'fija'}<i class="candado"></i>{/if}
        </button>
      {/each}
    </div>
    <button class="tecla icono" onclick={alEscribir} aria-label="Escribir un texto de golpe" title="Escribir un texto de golpe">
      <Type size={18} />
    </button>
    <button class="tecla icono" class:activa={panel} onclick={() => (panel = !panel)}
      aria-label={panel ? 'Menos teclas' : 'Más teclas y atajos'} aria-expanded={panel} title="Más teclas y atajos">
      {#if panel}<ChevronDown size={18} />{:else}<LayoutGrid size={17} />{/if}
    </button>
  </div>
</div>

<style>
  .barra-teclas {
    position: relative; z-index: 6; display: flex; flex-direction: column; background: rgba(13, 15, 21, 0.94);
    backdrop-filter: blur(20px) saturate(1.3); -webkit-backdrop-filter: blur(20px) saturate(1.3);
    border-top: 1px solid var(--borde); user-select: none; -webkit-user-select: none;
  }
  .fila { display: flex; align-items: center; gap: 6px; padding: 7px 8px; }
  .desliza {
    flex: 1; display: flex; gap: 6px; overflow-x: auto; scrollbar-width: none; min-width: 0;
    mask: linear-gradient(90deg, transparent 0, #000 8px, #000 calc(100% - 8px), transparent);
    -webkit-mask: linear-gradient(90deg, transparent 0, #000 8px, #000 calc(100% - 8px), transparent);
    padding: 0 4px;
  }
  .desliza::-webkit-scrollbar { display: none; }
  .tecla {
    position: relative; flex-shrink: 0; min-width: 42px; height: 40px; padding: 0 11px; border-radius: 10px;
    background: var(--superficie-2); border: 1px solid var(--borde-2); color: var(--texto);
    font: 560 13.5px/1 var(--letra); letter-spacing: -0.01em; box-shadow: 0 1px 0 rgba(255, 255, 255, 0.05) inset, 0 2px 0 rgba(0, 0, 0, 0.35);
    transition: background var(--rapido), border-color var(--rapido), transform 80ms;
    touch-action: manipulation;
  }
  .tecla:active { transform: translateY(1px); background: var(--superficie-3); box-shadow: none; }
  .tecla.icono { display: grid; place-items: center; padding: 0; width: 42px; color: var(--texto-2); }
  .tecla.icono.activa { color: var(--acento); border-color: rgba(34, 211, 238, 0.45); background: var(--acento-suave); }
  .tecla.mod { color: var(--texto-2); }
  .tecla.una { color: var(--acento); border-color: rgba(34, 211, 238, 0.6); box-shadow: 0 0 0 1px rgba(34, 211, 238, 0.25), 0 0 14px -2px rgba(34, 211, 238, 0.5); }
  .tecla.fija { color: #051018; background: var(--acento); border-color: var(--acento); box-shadow: 0 0 16px -2px rgba(34, 211, 238, 0.7); }
  .candado { position: absolute; top: 4px; right: 4px; width: 5px; height: 5px; border-radius: 50%; background: #051018; }

  .panel {
    max-height: min(46vh, 360px); overflow-y: auto; padding: 12px 10px 4px; border-bottom: 1px solid var(--borde);
    display: flex; flex-direction: column; gap: 12px; animation: aparecer var(--suave) both; overscroll-behavior: contain;
  }
  h3 { margin: 0 4px 7px; font-size: 11.5px; font-weight: 620; letter-spacing: 0.06em; text-transform: uppercase; color: var(--texto-3); }
  .rejilla { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 6px; }
  .rejilla.compacta { grid-template-columns: repeat(auto-fill, minmax(64px, 1fr)); }
  .atajo {
    display: flex; flex-direction: column; align-items: flex-start; justify-content: center; gap: 1px; min-height: 42px;
    padding: 6px 11px; border-radius: 10px; background: var(--superficie); border: 1px solid var(--borde);
    color: var(--texto); font: 540 13px/1.25 var(--letra); text-align: left; touch-action: manipulation;
  }
  .rejilla.compacta .atajo { align-items: center; text-align: center; }
  .atajo small { font-size: 11px; color: var(--texto-3); font-family: var(--mono); }
  .atajo:hover { border-color: var(--borde-2); }
  .atajo:active { background: var(--superficie-3); }
</style>
