<script setup lang="ts">
import { computed } from 'vue'
import type { Progress } from '../lib/progress'

const props = withDefaults(defineProps<{ progress: Progress; size?: number }>(), { size: 44 })
const R = 16; const C = 2 * Math.PI * R
const active = computed(() => props.progress.state === 'running' || props.progress.state === 'queued')
const indeterminate = computed(() => props.progress.pct === null)
const dash = computed(() => `${C * ((props.progress.pct ?? 25) / 100)} ${C}`)
</script>

<template>
  <svg v-if="active" class="pr" :class="{ spin: indeterminate }" :width="size" :height="size" viewBox="0 0 40 40" role="progressbar" :aria-valuenow="progress.pct ?? undefined">
    <circle cx="20" cy="20" :r="R" class="pr-bg" />
    <circle cx="20" cy="20" :r="R" class="pr-fg" :stroke-dasharray="dash" />
    <text v-if="!indeterminate" x="20" y="24" text-anchor="middle" class="pr-text">{{ progress.pct }}</text>
  </svg>
</template>
