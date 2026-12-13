<script setup lang="ts">
import { computed } from 'vue'
import { ICONS, MIRRORED, type IconName } from '../lib/icons'

const props = withDefaults(defineProps<{ name: IconName; size?: number; title?: string }>(), { size: 20 })
const body = computed(() => ICONS[props.name] ?? '')  // trusted constants only, never user text
const mirrored = computed(() => MIRRORED.has(props.name))
</script>

<template>
  <svg class="icon" :class="{ mirror: mirrored }" :width="size" :height="size" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"
    stroke-linecap="round" stroke-linejoin="round" :role="title ? 'img' : undefined" :aria-label="title" :aria-hidden="title ? undefined : 'true'" focusable="false" v-html="body" />
</template>
