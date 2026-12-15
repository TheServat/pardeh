<script setup lang="ts">
import { useId } from 'vue'
/** The Pisheyar mark (speech-bubble O around a play symbol) as inline SVG, so loaders can animate its parts. */
defineProps<{ size?: number; sweep?: boolean }>()
const uid = useId()
</script>

<template>
  <svg class="brand-mark" :class="{ sweep }" viewBox="0 0 100 100" :width="size ?? 64" :height="size ?? 64" aria-hidden="true">
    <defs>
      <linearGradient :id="uid + 'r'" gradientUnits="userSpaceOnUse" x1="24" y1="16" x2="76" y2="84"><stop offset="0" stop-color="#ffd08a" /><stop offset=".45" stop-color="#f59a4e" /><stop offset="1" stop-color="#e0503f" /></linearGradient>
    </defs>
    <g class="bm-bubble" :fill="`url(#${uid}r)`" :stroke="`url(#${uid}r)`" stroke-width="2" stroke-linejoin="round"><circle cx="52" cy="48" r="30" /><path d="M38 75 L22 82 L26 60 Z" /></g>
    <circle cx="52" cy="48" r="20" fill="#17143a" />
    <path class="bm-play" d="M47 38 L61 47 L47 56 Z" fill="#f6efe4" stroke="#f6efe4" stroke-width="4" stroke-linejoin="round" />
  </svg>
</template>
