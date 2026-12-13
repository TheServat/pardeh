<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import type { IconName } from '../lib/icons'
import Icon from './Icon.vue'
import { monotonic, type Progress } from '../lib/progress'

const props = withDefaults(defineProps<{ label: string; progress: Progress; readonly?: boolean; disabled?: boolean; primary?: boolean; icon?: IconName }>(), { readonly: false, disabled: false, primary: false })
const emit = defineEmits<{ start: [] }>()

const root = ref<HTMLElement>()
const main = ref<HTMLButtonElement>()
const idleW = ref(0)
const celebrating = ref(false)
let celebrateTimer: number | undefined
const reduced = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches

const visual = computed(() => {
  const s = props.progress.state
  return s === 'done' ? (celebrating.value ? 'done' : 'idle') : s
})
const busy = computed(() => visual.value === 'queued' || visual.value === 'running')

// Real value only, and never backwards within one attempt of one job.
let last: { key: string; pct: number } | null = null
const shown = computed(() => {
  const key = String(props.progress.jobId ?? '')
  const m = monotonic(last, key, props.progress.pct)
  if (m.pct !== null) last = { key, pct: m.pct }  // remembered so the next value can never be lower
  return m.pct
})
const indeterminate = computed(() => visual.value === 'running' && shown.value === null || visual.value === 'queued')

watch(() => props.progress.state, (now, before) => {
  if (now === 'done' && (before === 'running' || before === 'queued')) {
    celebrating.value = true
    clearTimeout(celebrateTimer)
    celebrateTimer = window.setTimeout(() => { celebrating.value = false }, 1900)
  }
})
onBeforeUnmount(() => clearTimeout(celebrateTimer))
onMounted(async () => { await nextTick(); idleW.value = main.value?.offsetWidth ?? 0 })
watch(() => props.label, async () => { await nextTick(); if (!busy.value) idleW.value = main.value?.scrollWidth ?? idleW.value })

const text = computed(() => {
  switch (visual.value) {
    case 'queued': return t('stage_queued')
    case 'running': return [t(props.progress.stage), props.progress.detail, shown.value !== null ? `${shown.value}%` : ''].filter(Boolean).join(' ')
    case 'done': return t('done')
    case 'failed': return t('retry')
    default: return props.label
  }
})
const width = computed(() => (busy.value ? Math.max(idleW.value, 250) : visual.value === 'done' ? Math.max(idleW.value, 120) : idleW.value) + 'px')

function squash(): void {  // rubber-band press feedback
  if (reduced || !root.value) return
  root.value.animate([{ transform: 'scale(1)' }, { transform: 'scale(1.09, .86)' }, { transform: 'scale(.95, 1.07)' }, { transform: 'scale(1)' }],
    { duration: 460, easing: 'cubic-bezier(.34, 1.56, .64, 1)' })
}
function click(): void {
  if (props.readonly || props.disabled || busy.value) return  // double clicks cannot create a second job
  emit('start')
}
const cancel = () => { if (props.progress.jobId) void api.cancelJob(props.progress.jobId).catch(() => undefined) }
</script>

<template>
  <span ref="root" class="pb" :class="[visual, { indeterminate, primary, readonly, reduced }]" :style="{ width: idleW ? width : undefined, '--p': (shown ?? 0) / 100 }"
    :title="visual === 'failed' ? progress.error : undefined" data-testid="progress-button" :data-state="visual">
    <button ref="main" type="button" class="pb-main" :disabled="disabled && !busy" :aria-busy="busy" @pointerdown="squash" @click="click">
      <span class="pb-track" aria-hidden="true"><i class="pb-fill" /><i class="pb-seg" /></span>
      <svg v-if="visual === 'done'" class="pb-check" viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><path d="M4 10.5l4 4 8-9" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" /></svg>
      <Icon v-if="icon && visual === 'idle'" :name="icon" :size="17" class="pb-icon" />
      <span class="pb-text">{{ text }}</span>
    </button>
    <button v-if="busy && !readonly" type="button" class="pb-x" :aria-label="t('cancel')" @click.stop="cancel"><Icon name="close" :size="14" /></button>
  </span>
</template>
