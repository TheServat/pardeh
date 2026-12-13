<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, type RouteLocationRaw } from 'vue-router'
import type { IconName } from '../lib/icons'
import Icon from './Icon.vue'

/**
 * The one button of the app. Variants: primary (amber), secondary, ghost, danger. Sizes: sm, md.
 * `round` makes an icon-only button, which must have a `label` (used as aria-label and tooltip).
 * Icons sit at the inline start (right in RTL); `loading` shows a spinner and ignores clicks.
 * Long-running jobs with real progress use ProgressButton instead.
 */
const props = withDefaults(defineProps<{
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'; size?: 'sm' | 'md'
  icon?: IconName; iconEnd?: IconName; round?: boolean; label?: string
  loading?: boolean; disabled?: boolean; to?: RouteLocationRaw; type?: 'button' | 'submit'; pressed?: boolean
}>(), { variant: 'secondary', size: 'md', type: 'button' })
const emit = defineEmits<{ click: [e: MouseEvent] }>()

const off = computed(() => props.disabled || props.loading)
const px = computed(() => (props.size === 'sm' ? 16 : 18))
function onClick(e: MouseEvent): void {
  if (off.value) { e.preventDefault(); return }  // a loading button can never fire twice
  emit('click', e)
}
</script>

<template>
  <component :is="to && !off ? RouterLink : 'button'" v-bind="to && !off ? { to } : { type, disabled: off }" class="btn" :class="['btn-' + variant, 'btn-' + size, { 'btn-round': round, 'is-loading': loading }]"
    :aria-label="round ? label : undefined" :title="round ? label : undefined" :aria-busy="loading || undefined" :aria-pressed="pressed" @click="onClick">
    <span v-if="loading" class="btn-spin" aria-hidden="true" />
    <Icon v-else-if="icon" :name="icon" :size="px" />
    <span v-if="!round && $slots.default" class="btn-label"><slot /></span>
    <Icon v-if="iconEnd && !round" :name="iconEnd" :size="px" />
  </component>
</template>
