<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { formatTime } from '../lib/cues'
import { latest } from '../lib/search'
import { seekPlayer } from '../lib/seek'
import { useJob } from '../stores'
import { guard, jobErrorText, notify, toastError } from '../toasts'
import type { Chapters } from '../types'
import ProgressButton from './ProgressButton.vue'

const props = defineProps<{ videoId: number }>()
const data = ref<Chapters>({ source: null, chapters: [] })
const prog = useJob(() => props.videoId, 'chapters')
const seq = latest()

async function load(): Promise<void> {
  const req = seq.begin()
  try { const c = await api.chapters(props.videoId, req.signal); if (req.current()) data.value = c } catch (e) {
    if (req.current() && (e as Error).name !== 'AbortError') toastError(e)
  }
}
onMounted(load)
onBeforeUnmount(() => seq.cancel())
watch(() => prog.value.state, (now, before) => {
  if (now === 'done' && (before === 'running' || before === 'queued')) { void load(); notify('success', t('chaptersDone')) }
  else if (now === 'failed' && before !== 'failed') notify('error', jobErrorText(prog.value.error), { detail: prog.value.error })
})
const generate = () => guard(async () => {
  const s = (await api.publicSettings()).settings
  await api.generateChapters(props.videoId, { lang: s.summary_lang, provider: s.summary_provider, force: data.value.source === 'llm' })
})
</script>

<template>
  <div class="chapter-list">
    <p v-if="data.source" class="small muted"><span class="chip plain">{{ t('chSrc_' + data.source) }}</span></p>
    <ol v-if="data.chapters.length" class="chapters">
      <li v-for="c in data.chapters" :key="c.start">
        <button type="button" class="chapter" @click="seekPlayer(c.start)"><span class="ts" dir="ltr">{{ formatTime(c.start) }}</span><span>{{ c.title }}</span></button>
      </li>
    </ol>
    <p v-else class="muted">{{ t('chaptersNone') }}</p>
    <div v-if="data.source !== 'youtube'" class="row">
      <ProgressButton :label="data.source ? '↻ ' + t('chaptersRegenerate') : '✦ ' + t('chaptersGenerate')" :progress="prog" @start="generate" />
    </div>
  </div>
</template>

<style scoped>
.chapter-list { display: grid; gap: .6rem; }
.chapters { list-style: none; margin: 0; padding: 0; display: grid; gap: .1rem; }
.chapter { width: 100%; display: flex; gap: .8rem; text-align: start; background: transparent; border-color: transparent; }
.chapter:hover { background: var(--raise); }
.ts { color: var(--amber); font-variant-numeric: tabular-nums; min-width: 3.5rem; }
</style>
