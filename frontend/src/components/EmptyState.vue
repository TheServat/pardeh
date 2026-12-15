<script setup lang="ts">
import { useId } from 'vue'
import type { IconName } from '../lib/icons'
import Icon from './Icon.vue'
import WordField from './WordField.vue'

/**
 * Empty or no-result state: the Pisheyar mark (speech-bubble O around a play symbol) on a soft indigo glow, two quiet subtitle
 * lines, and a small badge naming the context (`icon`: search, playlist, vocabulary...). The slot holds the one next action.
 */
withDefaults(defineProps<{ title: string; hint?: string; icon?: IconName }>(), { icon: 'play' })
const uid = useId()
</script>

<template>
  <div class="empty">
    <WordField class="full" :density="0.7" :strength="1.15" />
    <div class="empty-art" aria-hidden="true">
      <svg viewBox="0 0 220 150" width="220" height="150">
        <defs>
          <radialGradient :id="uid + 'g'" cx=".5" cy=".42" r=".6"><stop offset="0" stop-color="#6a62f0" stop-opacity=".42" /><stop offset="1" stop-color="#6a62f0" stop-opacity="0" /></radialGradient>
          <linearGradient :id="uid + 'r'" gradientUnits="userSpaceOnUse" x1="78" y1="14" x2="142" y2="86"><stop offset="0" stop-color="#ffd08a" /><stop offset=".45" stop-color="#f59a4e" /><stop offset="1" stop-color="#e0503f" /></linearGradient>
        </defs>
        <ellipse cx="110" cy="56" rx="104" ry="56" :fill="`url(#${uid}g)`" />
        <g class="ea-play" :fill="`url(#${uid}r)`" :stroke="`url(#${uid}r)`" stroke-width="2" stroke-linejoin="round">
          <circle cx="112" cy="52" r="34" /><path d="M92 80 L74 88 L79 64 Z" />
        </g>
        <circle cx="112" cy="52" r="23" fill="#17143a" />
        <path d="M107 41 L123 51 L107 61 Z" fill="#f6efe4" stroke="#f6efe4" stroke-width="4" stroke-linejoin="round" />
        <rect class="ea-line" x="58" y="108" width="104" height="7" rx="3.5" fill="currentColor" opacity=".16" />
        <rect class="ea-line l2" x="76" y="123" width="68" height="7" rx="3.5" fill="currentColor" opacity=".1" />
      </svg>
      <span class="empty-badge"><Icon :name="icon" :size="16" /></span>
    </div>
    <h3>{{ title }}</h3>
    <p v-if="hint" class="muted">{{ hint }}</p>
    <slot />
  </div>
</template>
