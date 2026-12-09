<script lang="ts">
  import { onMount } from 'svelte';
  import { Pencil, VolumeX, Volume2, LoaderCircle, Power } from '@lucide/svelte';
  import { tienda, type BotonRapido } from '../../lib/tienda.svelte';
  import { get, post } from '../../lib/api';
  import { icono, COLORES } from '../../lib/iconos';
  import Hoja from '../../lib/ui/Hoja.svelte';
  import Boton from '../../lib/ui/Boton.svelte';
  import EditorBotones from './EditorBotones.svelte';

  let { compacto = false, alPulsar }: { compacto?: boolean; alPulsar?: () => void } = $props();

  let pulsando = $state('');
  let confirmar = $state<BotonRapido | null>(null);
  let hojaConfirmar = $state(false);
  let editor = $state(false);
  let volumen = $state<{ nivel: number; silencio: boolean } | null>(null);
  let arrastrando = false;
  let temporizador: ReturnType<typeof setTimeout> | null = null;
  let apagadoHasta = $state(0);

  const confirmables = $derived(new Set(tienda.catalogo.filter((c) => c.confirmar).map((c) => c.id)));
  const quedan = $derived(Math.max(0, Math.round(apagadoHasta - (tienda.ahora + tienda.desfase))));

  onMount(() => {
    if (!tienda.botones.length) tienda.cargarBotones().catch(() => {});
    get<{ volumen: { nivel: number; silencio: boolean } | null }>('/api/volumen').then((r) => (volumen = r.volumen)).catch(() => {});
  });

  function pide(b: BotonRapido) {
    if (b.accion.tipo === 'sistema' && confirmables.has(b.accion.id)) {
      confirmar = b;
      hojaConfirmar = true;
      return;
    }
    pulsar(b);
  }

  async function pulsar(b: BotonRapido) {
    hojaConfirmar = false;
    pulsando = b.id;
    navigator.vibrate?.(8);
    const r = await tienda.hacer<{ texto: string; apagado: number | null }>('POST', `/api/botones/${b.id}/pulsar`, {});
    pulsando = '';
    if (!r) return;
    tienda.avisar('ok', r.texto || b.nombre, undefined, 2200);
    apagadoHasta = r.apagado ?? 0;
    if (b.accion.tipo === 'sistema' && (b.accion.id.startsWith('volumen') || b.accion.id === 'silencio')) {
      get<{ volumen: { nivel: number; silencio: boolean } | null }>('/api/volumen').then((x) => (volumen = x.volumen)).catch(() => {});
    }
    alPulsar?.();
  }

  async function cancelarApagado() {
    const r = await tienda.hacer('POST', '/api/accion', { accion: { tipo: 'sistema', id: 'cancelar_apagado' } }, 'Apagado cancelado');
    if (r) apagadoHasta = 0;
  }

  function moverVolumen(n: number) {
    if (!volumen) return;
    volumen = { ...volumen, nivel: n };
    if (temporizador) clearTimeout(temporizador);
    temporizador = setTimeout(async () => {
      try {
        const r = await post<{ volumen: { nivel: number; silencio: boolean } }>('/api/volumen', { nivel: n });
        if (!arrastrando) volumen = r.volumen;
      } catch (e) {
        tienda.avisar('error', (e as Error).message);
      }
    }, 120);
  }

  async function alternarSilencio() {
    if (!volumen) return;
    const r = await tienda.hacer<{ volumen: { nivel: number; silencio: boolean } }>('POST', '/api/volumen', { silencio: !volumen.silencio });
    if (r) volumen = r.volumen;
  }
</script>

<div class="rapidos" class:compacto>
  {#if quedan > 0}
    <div class="apagando" role="alert">
      <Power size={17} />
      <span>El PC se apagará en <strong class="numeros">{quedan} s</strong></span>
      <Boton tam="s" variante="peligro" onclick={cancelarApagado}>Cancelar</Boton>
    </div>
  {/if}

  {#if volumen}
    <div class="volumen">
      <button class="silencio" class:activo={volumen.silencio} onclick={alternarSilencio}
        aria-label={volumen.silencio ? 'Quitar el silencio' : 'Silenciar'} aria-pressed={volumen.silencio}>
        {#if volumen.silencio}<VolumeX size={18} />{:else}<Volume2 size={18} />{/if}
      </button>
      <input type="range" min="0" max="100" step="1" value={volumen.nivel} aria-label="Volumen del PC"
        style="--pct: {volumen.nivel}%"
        onpointerdown={() => (arrastrando = true)} onpointerup={() => (arrastrando = false)}
        oninput={(e) => moverVolumen(Number((e.currentTarget as HTMLInputElement).value))} />
      <span class="nivel numeros">{volumen.nivel}</span>
    </div>
  {/if}

  <div class="rejilla">
    {#each tienda.botones as b (b.id)}
      {@const Icono = icono(b.icono)}
      {@const c = COLORES[b.color] ?? COLORES.cian}
      <button class="boton-rapido" onclick={() => pide(b)} disabled={!!pulsando} style="--tinte: {c.fondo}; --color: {c.texto}" title={b.nombre}>
        <span class="icono">
          {#if pulsando === b.id}<LoaderCircle size={20} class="gira" />{:else}<Icono size={20} strokeWidth={2} />{/if}
        </span>
        <span class="nombre">{b.nombre}</span>
      </button>
    {/each}
    <button class="boton-rapido editar" onclick={() => (editor = true)} title="Cambiar los botones">
      <span class="icono"><Pencil size={18} /></span>
      <span class="nombre">Editar</span>
    </button>
  </div>
</div>

<Hoja bind:abierta={hojaConfirmar} titulo="¿{confirmar?.nombre}?" ancho={400}
  subtitulo={confirmar?.accion.tipo === 'sistema' && ['apagar', 'reiniciar'].includes(confirmar.accion.id)
    ? 'Tendrás 20 segundos para cancelarlo.' : 'Se hará en el PC ahora mismo.'}>
  {#snippet pie()}
    <Boton variante="fantasma" onclick={() => (hojaConfirmar = false)}>Cancelar</Boton>
    <Boton variante="peligro" onclick={() => confirmar && pulsar(confirmar)}>{confirmar?.nombre}</Boton>
  {/snippet}
</Hoja>

<EditorBotones bind:abierta={editor} />

<style>
  .rapidos { display: flex; flex-direction: column; gap: 14px; }
  .apagando {
    display: flex; align-items: center; gap: 10px; padding: 10px 10px 10px 14px; border-radius: 14px;
    background: var(--error-suave); border: 1px solid rgba(248, 113, 113, 0.25); color: var(--error); font-size: 14px;
  }
  .apagando span { flex: 1; color: var(--texto); }
  .volumen { display: flex; align-items: center; gap: 12px; }
  .silencio {
    flex: none; display: grid; place-items: center; width: 36px; height: 36px; border-radius: 11px; border: 0;
    background: var(--superficie-2); color: var(--texto-2);
  }
  .silencio.activo { background: var(--error-suave); color: var(--error); }
  input[type='range'] {
    flex: 1; height: 6px; appearance: none; border-radius: 99px; outline: none; cursor: pointer;
    background: linear-gradient(90deg, var(--acento) 0, var(--acento-2) var(--pct), var(--superficie-3) var(--pct));
  }
  input[type='range']::-webkit-slider-thumb {
    appearance: none; width: 20px; height: 20px; border-radius: 50%; background: #f4f6fa; box-shadow: 0 2px 8px rgba(0, 0, 0, 0.5);
  }
  input[type='range']::-moz-range-thumb { width: 20px; height: 20px; border: 0; border-radius: 50%; background: #f4f6fa; }
  input[type='range']:focus-visible { box-shadow: var(--anillo); }
  .nivel { width: 28px; text-align: right; font-size: 13px; color: var(--texto-2); }
  .rejilla { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 8px; }
  .compacto .rejilla { grid-template-columns: repeat(auto-fill, minmax(84px, 1fr)); }
  .boton-rapido {
    display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 14px 6px 11px; border-radius: 16px;
    border: 1px solid var(--borde); background: var(--fondo-2); color: var(--texto);
    transition: border-color var(--rapido), transform var(--rapido), background var(--rapido);
  }
  .boton-rapido:hover:not(:disabled) { border-color: var(--borde-2); background: var(--superficie-2); }
  .boton-rapido:active:not(:disabled) { transform: scale(0.95); }
  .boton-rapido:disabled { cursor: default; }
  .boton-rapido .icono {
    display: grid; place-items: center; width: 42px; height: 42px; border-radius: 14px; background: var(--tinte); color: var(--color);
  }
  .boton-rapido .nombre {
    max-width: 100%; font-size: 12.5px; font-weight: 540; line-height: 1.25; text-align: center;
    display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }
  .editar { border-style: dashed; color: var(--texto-2); }
  .editar .icono { background: transparent; color: var(--texto-3); }
</style>
