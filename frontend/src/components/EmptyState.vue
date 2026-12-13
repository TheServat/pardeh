<script setup lang="ts">
defineProps<{ title: string; hint?: string }>()
</script>

<template>
  <div class="empty">
    <svg viewBox="0 0 200 120" width="220" aria-hidden="true">
      <defs>
        <linearGradient id="drape" x1="0" x2="1"><stop offset="0" stop-color="#3a1f2b" /><stop offset=".5" stop-color="#5b2b3a" /><stop offset="1" stop-color="#2d1822" /></linearGradient>
        <radialGradient id="beam" cx=".5" cy="0" r="1"><stop offset="0" stop-color="#f0a24a" stop-opacity=".55" /><stop offset="1" stop-color="#f0a24a" stop-opacity="0" /></radialGradient>
      </defs>
      <rect x="40" y="0" width="120" height="120" fill="url(#beam)" />
      <path d="M0 0h88c-6 30-10 60-4 120H0z" fill="url(#drape)" />
      <path d="M200 0h-88c6 30 10 60 4 120h84z" fill="url(#drape)" />
      <rect x="0" y="0" width="200" height="8" fill="#1e1c26" />
    </svg>
    <h3>{{ title }}</h3>
    <p v-if="hint" class="muted">{{ hint }}</p>
    <slot />
  </div>
</template>
