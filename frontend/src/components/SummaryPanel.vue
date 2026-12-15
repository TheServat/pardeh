<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ApiError, api } from '../api'
import { t } from '../i18n'
import { renderMarkdown } from '../lib/markdown'
import { latest } from '../lib/search'
import { seekPlayer, timestampFromEvent } from '../lib/seek'
import { useJob } from '../stores'
import { guard, jobErrorText, notify, toastError } from '../toasts'
import type { LlmProvider, Summary, SummaryLength } from '../types'
import ProgressButton from './ProgressButton.vue'

const props = defineProps<{ videoId: number }>()
const provider = ref<LlmProvider>('gemini')
const lang = ref<'fa' | 'en'>('fa')
const length = ref<SummaryLength>('short')
const summary = ref<Summary | null>(null)
const loaded = ref(false)
const prog = useJob(() => props.videoId, 'summarize')
const guardLoad = latest()  // a slow response for an older selection must never replace a newer one

const html = computed(() => (summary.value ? renderMarkdown(summary.value.markdown) : ''))
const downloadUrl = computed(() => `/api/videos/${props.videoId}/summary.md?lang=${lang.value}&length=${length.value}`)

async function load(): Promise<void> {
  const req = guardLoad.begin()
  try {
    const s = await api.summary(props.videoId, lang.value, length.value, req.signal)
    if (req.current()) summary.value = s
  } catch (e) {
    if (!req.current() || (e as Error).name === 'AbortError') return
    if (e instanceof ApiError && e.status === 404) summary.value = null  // simply not generated yet
    else toastError(e)
  } finally { if (req.current()) loaded.value = true }
}

let initializing = true  // applying saved defaults must not trigger a second load
onMounted(async () => {
  try {
    const s = (await api.publicSettings()).settings
    provider.value = s.summary_provider; lang.value = s.summary_lang; length.value = s.summary_length
  } catch { /* defaults are fine */ }
  await nextTick(); initializing = false
  await load()
})
onBeforeUnmount(() => guardLoad.cancel())

// Changing a picker reloads the matching summary and remembers the choice (partial patch, other settings untouched).
watch([lang, length], () => { if (initializing) return; summary.value = null; void load() })
const remember = () => { void api.saveSettings({ summary_provider: provider.value, summary_lang: lang.value, summary_length: length.value }).catch(() => undefined) }

watch(() => prog.value.state, (now, before) => {
  if (now === 'done' && (before === 'running' || before === 'queued')) { void load(); notify('success', t('sumDone')) }
  else if (now === 'failed' && before !== 'failed') notify('error', jobErrorText(prog.value.error), { detail: prog.value.error })
})

const start = () => guard(async () => {
  remember()
  const r = await api.requestSummary(props.videoId, { lang: lang.value, length: length.value, provider: provider.value, force: !!summary.value })
  if (r.cached) await load()
})
const copy = () => guard(async () => { await navigator.clipboard.writeText(summary.value?.markdown ?? ''); notify('success', t('sumCopied')) })
const remove = () => guard(async () => { if (confirm(t('deleteConfirm'))) { await api.deleteSummary(props.videoId, lang.value, length.value); summary.value = null } })
const onClick = (e: MouseEvent) => { const sec = timestampFromEvent(e); if (sec !== null) seekPlayer(sec) }
</script>

<template>
  <div class="summary-panel">
    <div class="row pickers">
      <label class="small muted">{{ t('sumProvider') }}
        <select v-model="provider" @change="remember"><option value="gemini">Gemini</option><option value="openrouter">OpenRouter</option><option value="ollama">Ollama</option></select></label>
      <label class="small muted">{{ t('sumLang') }}
        <select v-model="lang" @change="remember"><option value="fa">{{ t('persian') }}</option><option value="en">{{ t('english') }}</option></select></label>
      <label class="small muted">{{ t('sumLength') }}
        <select v-model="length" @change="remember"><option value="short">{{ t('lenShort') }}</option><option value="detailed">{{ t('lenDetailed') }}</option></select></label>
    </div>
    <div class="row actions">
      <ProgressButton :label="summary ? '↻ ' + t('sumRegenerate') : '✦ ' + t('sumGenerate')" :progress="prog" primary @start="start" />
      <template v-if="summary">
        <button type="button" class="quiet" @click="copy">{{ t('sumCopy') }}</button>
        <a class="quiet" :href="downloadUrl" download>{{ t('sumDownload') }}</a>
        <button type="button" class="quiet" @click="remove">{{ t('sumDelete') }}</button>
      </template>
    </div>
    <p v-if="summary?.stale" class="small error" data-testid="stale">{{ t('sumStale') }}</p>
    <article v-if="summary" class="md" dir="auto" @click="onClick" v-html="html" />
    <p v-else-if="loaded" class="muted">{{ t('sumNone') }}</p>
    <p v-if="summary" class="small muted">{{ t('sumBy') }} {{ summary.provider }}{{ summary.model ? ' · ' + summary.model : '' }}</p>
  </div>
</template>

<style scoped>
.summary-panel { display: grid; gap: .7rem; }
.pickers label { display: grid; gap: .15rem; }
.md :deep(h2), .md :deep(h3), .md :deep(h4) { margin: .9rem 0 .3rem; }
.md :deep(blockquote) { margin: .4rem 0; padding: .3rem .8rem; border-inline-start: 3px solid var(--amber); background: var(--raise); border-radius: 8px; }
.md :deep(ul) { padding-inline-start: 1.2rem; margin: .3rem 0; }
.md :deep(a.ts) { color: var(--amber); font-variant-numeric: tabular-nums; direction: ltr; unicode-bidi: isolate; padding: 0 .25rem; border-radius: 6px; }
.md :deep(a.ts:hover) { background: var(--raise); }
</style>
