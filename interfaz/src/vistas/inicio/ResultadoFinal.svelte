<script lang="ts">
  import { CircleCheck, CircleX, CircleStop, RotateCcw, FileText, X, Volume2, VolumeX } from '@lucide/svelte';
  import { tienda } from '../../lib/tienda.svelte';
  import { NOMBRE_MODO } from '../../lib/textos';
  import { duracion } from '../../lib/formato';
  import { post } from '../../lib/api';
  import Boton from '../../lib/ui/Boton.svelte';
  import { lecturaDisponible, leerEnVozAlta } from '../../lib/voz.svelte';

  const f = $derived(tienda.ultimoFin);
  const tipo = $derived(f?.detenido ? 'parada' : f?.ok ? 'ok' : 'fallo');
  const Icono = $derived(tipo === 'ok' ? CircleCheck : tipo === 'parada' ? CircleStop : CircleX);
  let repitiendo = $state(false);
  let callar: (() => void) | null = $state(null);
  const puedeLeer = lecturaDisponible();

  function escuchar() {
    if (callar) {
      callar();
      callar = null;
      return;
    }
    if (!f) return;
    const parar = leerEnVozAlta(f.resumen || (tipo === 'ok' ? 'Hecho.' : 'No lo terminó.'));
    callar = parar;
    // se apaga el botón al acabar (calculado por encima: ~14 caracteres por segundo)
    setTimeout(() => { if (callar === parar) callar = null; }, Math.min(90000, 1500 + (f.resumen?.length ?? 10) * 75));
  }

  async function repetir() {
    if (!f) return;
    repitiendo = true;
    try {
      await post('/api/ejecutar', { modo: f.modo, instruccion: f.instruccion, repeticiones: 1 });
      tienda.ultimoFin = null;
    } catch (e) {
      tienda.avisar('error', (e as Error).message);
    } finally {
      repitiendo = false;
    }
  }
</script>

{#if f}
  <section class="fin {tipo}" aria-live="polite">
    <div class="icono"><Icono size={22} strokeWidth={2.2} /></div>
    <div class="cuerpo">
      <div class="cabeza">
        <h3>{tipo === 'ok' ? 'Hecho' : tipo === 'parada' ? 'Detenida' : 'No lo terminó'}</h3>
        <span class="terciario diminuto">{NOMBRE_MODO[f.modo] ?? f.modo} · {duracion(f.segundos)}</span>
        <button class="cerrar" onclick={() => (tienda.ultimoFin = null)} aria-label="Cerrar"><X size={16} /></button>
      </div>
      <p class="instruccion secundario">{f.instruccion}</p>
      {#if f.resumen}<p class="resumen">{f.resumen}</p>{/if}
      <div class="acciones">
        <Boton tam="s" icono={RotateCcw} cargando={repitiendo} onclick={repetir} deshabilitado={tienda.ocupado}>Repetir</Boton>
        {#if puedeLeer && f.resumen}
          <Boton tam="s" variante="fantasma" icono={callar ? VolumeX : Volume2} onclick={escuchar}>{callar ? 'Callar' : 'Escuchar'}</Boton>
        {/if}
        {#if f.archivo}
          <Boton tam="s" variante="fantasma" icono={FileText} onclick={() => (location.hash = `#/resultados/${encodeURIComponent(f.archivo!)}`)}>
            Ver resultado
          </Boton>
        {/if}
      </div>
    </div>
  </section>
{/if}

<style>
  .fin {
    display: flex; gap: 14px; padding: 18px; border-radius: var(--radio-l); background: var(--superficie);
    border: 1px solid var(--borde); box-shadow: var(--sombra); animation: aparecer var(--suave) both;
  }
  .icono {
    flex: none; display: grid; place-items: center; width: 40px; height: 40px; border-radius: 12px;
  }
  .ok .icono { background: var(--ok-suave); color: var(--ok); }
  .fallo .icono { background: var(--aviso-suave); color: var(--aviso); }
  .parada .icono { background: var(--superficie-3); color: var(--texto-2); }
  .cuerpo { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
  .cabeza { display: flex; align-items: baseline; gap: 10px; }
  .cerrar {
    margin-left: auto; align-self: center; display: grid; place-items: center; width: 28px; height: 28px; border: 0;
    border-radius: 8px; background: none; color: var(--texto-3);
  }
  .cerrar:hover { background: var(--superficie-2); color: var(--texto); }
  .instruccion { font-size: 13.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .resumen {
    font-size: 14.5px; line-height: 1.5; white-space: pre-wrap; overflow-wrap: anywhere; max-height: 220px; overflow: auto;
  }
  .acciones { display: flex; gap: 8px; margin-top: 6px; flex-wrap: wrap; }
</style>
