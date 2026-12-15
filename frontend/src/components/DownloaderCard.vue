<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { internet } from '../lib/connection'
import { quietError } from '../toasts'
import type { DownloaderStatus } from '../types'
import Icon from './Icon.vue'

/**
 * The yt-dlp row of Settings > System: the version that is in use (built in or updated), a check for a newer one, and the
 * update with its progress. The engine runs the update in the background (one at a time); this card polls while it runs.
 * Nothing here is a toast: normal situations (offline, PyPI down, a rejected download) are calm inline notes with codes the
 * texts are looked up from. Answers that arrive late never overwrite newer ones (sequence number plus job id).
 */
const st = ref<DownloaderStatus | null>(null)
const busy = ref(false)  // a click is being sent
const failedLoad = ref(false)
let seq = 0, ctl: AbortController | null = null, timer: ReturnType<typeof setTimeout> | undefined, alive = true

const running = computed(() => st.value?.job?.state === 'running')
const offline = computed(() => internet.value === 'offline')

function apply(s: DownloaderStatus): void {
  const cur = st.value?.job?.id ?? 0
  if (s.job && s.job.id < cur) return  // an answer about an older job
  st.value = s; failedLoad.value = false
  clearTimeout(timer)
  if (alive && s.job?.state === 'running') timer = setTimeout(() => { void refresh() }, 1000)
}

async function refresh(): Promise<void> {
  const n = ++seq
  ctl?.abort(); ctl = new AbortController()
  try {
    const s = await api.downloader(ctl.signal)
    if (n === seq && alive) apply(s)
  } catch (e) {
    if (n === seq && alive) { failedLoad.value = quietError(e) !== undefined; if (running.value) timer = setTimeout(() => { void refresh() }, 3000) }
  }
}

async function act(call: () => Promise<DownloaderStatus>): Promise<void> {
  if (busy.value) return
  busy.value = true
  ++seq; ctl?.abort()  // whatever poll is in flight is older than this answer
  try { const s = await call(); if (alive) apply(s) } catch (e) { quietError(e); void refresh() } finally { busy.value = false }
}
const check = () => act(api.checkDownloader)
const update = () => act(api.updateDownloader)
const revert = () => act(api.revertDownloader)

onMounted(() => { void refresh() })
onBeforeUnmount(() => { alive = false; clearTimeout(timer); ctl?.abort() })

const sourceLabel = computed(() => st.value?.source === 'updated' ? t('ytd_updated') : st.value?.source === 'dev' ? t('ytd_source') : t('ytd_builtin'))
const fill = (key: string, v: string) => t(key).replace('{v}', v)

/** One calm line about what happened or what is going on, with the technical reason kept for "Details". */
const note = computed<{ kind: 'info' | 'ok' | 'warn'; text: string; detail?: string } | null>(() => {
  const s = st.value
  if (!s) return null
  const job = s.job
  if (job?.state === 'running') return { kind: 'info', text: t('ytd_phase_' + (job.phase === 'verifying' ? 'downloading' : job.phase)) }
  if (job?.state === 'failed') return { kind: 'warn', text: t(job.error), detail: job.detail || undefined }
  if (job?.state === 'done' && job.outcome === 'updated') return { kind: 'ok', text: fill(job.applied ? 'ytd_done_applied' : 'ytd_done_later', job.to) }
  if (job?.state === 'done') return { kind: 'ok', text: t('ytd_done_current') }
  if (s.pending) return { kind: 'info', text: fill('ytd_pending', s.pending) }
  if (s.bad) return { kind: 'warn', text: fill('ytd_bad', s.bad.version), detail: s.bad.reason }
  if (s.check_error) return { kind: 'warn', text: t(s.check_error) }
  if (s.update_available) return { kind: 'info', text: fill('ytd_available', s.latest) }
  if (s.latest) return { kind: 'ok', text: t('ytd_upToDate') }
  return null
})
</script>

<template>
  <div class="dl" data-testid="downloader">
    <div class="tool"><b dir="ltr">yt-dlp</b><span dir="ltr" data-testid="dl-version">{{ st?.installed ?? '…' }}</span><em class="chip" data-testid="dl-source">{{ sourceLabel }}</em>
      <em v-if="st?.latest && st.update_available" class="chip new" dir="ltr">{{ fill('ytd_latest', st.latest) }}</em></div>
    <button type="button" :disabled="busy || running || offline" data-testid="dl-check" @click="check"><Icon name="refresh" :size="16" /> {{ t('ytd_check') }}</button>
    <button type="button" :disabled="busy || running || offline" data-testid="dl-update" @click="update"><Icon name="download" :size="16" /> {{ t('updateDownloader') }}</button>
    <button v-if="st?.can_revert && st.source === 'updated'" type="button" class="ghost" :disabled="busy || running" data-testid="dl-revert" @click="revert">{{ t('ytd_revert') }}</button>
    <div v-if="note" class="note" :class="note.kind" role="status" data-testid="dl-note"><span dir="auto">{{ note.text }}</span>
      <details v-if="note.detail"><summary>{{ t('details') }}</summary><code dir="ltr">{{ note.detail }}</code></details></div>
    <div v-else-if="failedLoad" class="note warn" role="status" data-testid="dl-note">{{ t('err_network') }}</div>
  </div>
</template>

<style scoped>
.dl { display: contents; }
.tool { display: flex; gap: .5rem; align-items: center; padding: .45rem .8rem; border-radius: 10px; background: var(--surface-2); border: 1px solid var(--line); font-size: var(--fs-sm); }
.tool span { color: var(--ok); }
.chip { font-style: normal; font-size: var(--fs-xs); padding: .05rem .5rem; border-radius: 999px; background: var(--surface-3); color: var(--muted); }
.chip.new { background: var(--amber-soft); color: var(--text); }
.note { flex-basis: 100%; margin: 0; padding: .5rem .75rem; border-radius: var(--r-md); background: var(--surface-2); font-size: var(--fs-sm); text-align: start; }
.note.warn { background: var(--amber-soft); } .note.ok { background: var(--surface-2); }
.note details { margin-top: .25rem; font-size: var(--fs-xs); color: var(--muted); } .note code { display: block; overflow-wrap: anywhere; }
</style>
