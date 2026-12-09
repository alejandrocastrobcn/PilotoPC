<script lang="ts">
  import { ClipboardCopy, X } from '@lucide/svelte';
  import { tienda, type EntradaPortapapeles } from '../../lib/tienda.svelte';
  import { copiarTexto, copiarImagen } from '../../lib/portapapeles';

  let visible = $state<EntradaPortapapeles | null>(null);
  let temporizador: ReturnType<typeof setTimeout> | null = null;
  let ultimo = '';

  $effect(() => {
    const c = tienda.copiadoEnPC;
    if (!c?.id || c.id === ultimo || tienda.esLocal || tienda.hojaPortapapeles) return;
    ultimo = c.id;
    visible = c;
    if (temporizador) clearTimeout(temporizador);
    temporizador = setTimeout(() => (visible = null), 9000);
  });

  const resumen = $derived(!visible ? '' : visible.tipo === 'texto' ? `«${(visible.texto ?? '').replace(/\s+/g, ' ').slice(0, 60)}»`
    : visible.tipo === 'imagen' ? `una imagen ${visible.ancho}×${visible.alto}`
    : `${visible.archivos?.length ?? 0} ${visible.archivos?.length === 1 ? 'archivo' : 'archivos'}`);

  async function copiar() {
    const v = visible;
    if (!v) return;
    if (v.tipo === 'archivos' || v.grande) {
      tienda.hojaPortapapeles = true;
      visible = null;
      return;
    }
    const ok = v.tipo === 'texto' ? await copiarTexto(v.texto ?? '') : await copiarImagen(v.url!);
    visible = null;
    tienda.avisar(ok ? 'ok' : 'aviso', ok ? 'Copiado en este dispositivo' : 'No me deja copiarlo aquí', ok ? undefined : 'Ábrelo en Portapapeles.', 2500);
  }
</script>

{#if visible}
  <div class="chip" role="status">
    <span class="icono"><ClipboardCopy size={16} /></span>
    <button class="texto" onclick={() => { tienda.hojaPortapapeles = true; visible = null; }}>
      <strong>Copiado en el PC</strong>
      <span>{resumen}</span>
    </button>
    <button class="copiar" onclick={copiar}>{visible.tipo === 'archivos' || visible.grande ? 'Ver' : 'Copiar aquí'}</button>
    <button class="cerrar" onclick={() => (visible = null)} aria-label="Cerrar"><X size={15} /></button>
  </div>
{/if}

<style>
  .chip {
    position: fixed; z-index: 60; top: calc(12px + var(--seguro-arriba)); left: 50%; translate: -50% 0;
    display: flex; align-items: center; gap: 10px; padding: 6px 6px 6px 8px; width: max-content; max-width: min(520px, calc(100vw - 24px));
    border-radius: 99px; background: rgba(22, 26, 35, 0.94); border: 1px solid rgba(34, 211, 238, 0.3);
    backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px); box-shadow: 0 16px 40px -14px rgba(0, 0, 0, 0.8), 0 0 24px -10px rgba(34, 211, 238, 0.5);
    animation: bajar 280ms cubic-bezier(0.2, 0.7, 0.2, 1) both;
  }
  .icono { flex: none; display: grid; place-items: center; width: 30px; height: 30px; border-radius: 50%; background: var(--acento-suave); color: var(--acento); }
  .texto { flex: 1; min-width: 0; display: flex; flex-direction: column; border: 0; background: none; padding: 0; color: var(--texto); text-align: left; line-height: 1.25; }
  .texto strong { font-size: 12.5px; font-weight: 600; }
  .texto span { font-size: 12.5px; color: var(--texto-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .copiar { flex: none; height: 32px; padding: 0 14px; border: 0; border-radius: 99px; background: var(--degradado); color: #061018; font-weight: 620; font-size: 13px; }
  .cerrar { flex: none; display: grid; place-items: center; width: 28px; height: 28px; border: 0; border-radius: 50%; background: none; color: var(--texto-3); }
  @keyframes bajar { from { opacity: 0; transform: translateY(-14px); } }
</style>
