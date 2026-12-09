<script lang="ts">
  let { tam = 30 }: { tam?: number } = $props();
  // ids únicos: si hay varios logos y uno está oculto (display: none), su degradado no se pinta en los demás
  const u = Math.random().toString(36).slice(2, 8);
</script>

<svg width={tam} height={tam} viewBox="0 0 64 64" aria-hidden="true">
  <defs>
    <linearGradient id="logo-g-{u}" gradientUnits="userSpaceOnUse" x1="10" y1="12" x2="54" y2="54">
      <stop offset="0" stop-color="#22d3ee" /><stop offset="1" stop-color="#8b5cf6" />
    </linearGradient>
    <radialGradient id="logo-f-{u}" cx="30%" cy="18%" r="95%">
      <stop offset="0" stop-color="#1c2230" /><stop offset="1" stop-color="#0b0d12" />
    </radialGradient>
  </defs>
  <rect width="64" height="64" rx="15" fill="url(#logo-f-{u})" />
  <rect x="10.5" y="13.5" width="43" height="29" rx="7.5" fill="none" stroke="url(#logo-g-{u})" stroke-width="3.4" />
  <circle cx="25" cy="28" r="3.8" fill="#22d3ee" />
  <circle cx="39" cy="28" r="3.8" fill="#a78bfa" />
  <path d="M32 42.5V49M24 50.5h16" stroke="url(#logo-g-{u})" stroke-width="3.4" stroke-linecap="round" />
</svg>
