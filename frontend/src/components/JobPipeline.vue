<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../i18n'
import type { Job } from '../types'
import Icon from './Icon.vue'

/**
 * A job as a small pipeline: download, transcribe, translate. The stage the job belongs to is lit and its connector fills with the real
 * progress (a transform, not a width); earlier stages show as done. Jobs outside the pipeline (summary, chapters) render nothing.
 */
const props = defineProps<{ kind: Job['kind']; status: Job['status']; progress: number }>()
const STAGES = [
  { id: 'download', icon: 'download', label: 'ds_pipeDownload' },
  { id: 'transcribe', icon: 'subtitles', label: 'ds_pipeTranscribe' },
  { id: 'translate', icon: 'translate', label: 'ds_pipeTranslate' },
] as const
const index = computed(() => (props.kind === 'download' || props.kind === 'resolve' ? 0 : props.kind === 'transcribe' ? 1 : props.kind === 'translate' ? 2 : -1))
const state = (i: number): 'done' | 'now' | 'next' => (i < index.value || (i === index.value && props.status === 'done') ? 'done' : i === index.value ? 'now' : 'next')
const fill = (i: number) => (i < index.value ? 1 : i === index.value ? (props.status === 'done' ? 1 : Math.min(1, Math.max(0, props.progress))) : 0)
</script>

<template>
  <ol v-if="index >= 0" class="pipe" :class="status" :aria-label="t('jobs')">
    <li v-for="(s, i) in STAGES" :key="s.id" :class="state(i)" :aria-current="state(i) === 'now' ? 'step' : undefined">
      <span class="pipe-node"><Icon :name="state(i) === 'done' ? 'check' : s.icon" :size="13" /></span>
      <span class="pipe-label">{{ t(s.label) }}</span>
      <i v-if="i < STAGES.length - 1" class="pipe-link" aria-hidden="true"><b :style="{ '--f': fill(i) }" /></i>
    </li>
  </ol>
</template>
