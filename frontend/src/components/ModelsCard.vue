<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ApiError, api } from '../api'
import { t } from '../i18n'
import { formatBytes } from '../lib/cues'
import { anyDownloading, byRole, errorKey, formatEta, formatSpeed, progressOf } from '../lib/localModels'
import { guard } from '../toasts'
import { onExternalClick } from '../lib/safeUrl'
import type { LocalModel, LocalModels } from '../types'
import Button from './Button.vue'

/** Local model manager: lists the downloadable speech and translation models and installs / cancels / removes them. */
const data = ref<LocalModels | null>(null)
const loadFailed = ref(false)  // shown inline: loading the list is never a toast (it is not a user action)
const emit = defineEmits<{ unavailable: [] }>()  // an older backend without the model manager answers 404
const pending = ref(new Set<string>())  // ids with a click in flight (a second click is ignored)
let seq = 0                              // only the newest response may update the screen
let timer: ReturnType<typeof setInterval> | null = null
let ctl: AbortController | null = null
let alive = true

async function load(): Promise<void> {
  const mine = ++seq
  ctl?.abort()
  ctl = new AbortController()
  try {
    const r = await api.localModels(ctl.signal)
    if (alive && mine === seq) { data.value = r; loadFailed.value = false }
  } catch (e) {
    if (e instanceof Error && e.name === 'AbortError') return
    if (mine !== seq || !alive) return
    if (e instanceof ApiError && e.status === 404) emit('unavailable')
    else loadFailed.value = !data.value  // later poll failures stay quiet: the next tick retries
  }
}

const models = computed(() => data.value?.models ?? [])
const polling = computed(() => anyDownloading(models.value))
// Poll once a second only while something downloads; stop when idle and on unmount (no leaked timers).
watch(polling, (on) => {
  if (on && !timer) timer = setInterval(() => void load(), 1000)
  if (!on && timer) { clearInterval(timer); timer = null }
})
onMounted(() => void load())
onBeforeUnmount(() => { alive = false; ctl?.abort(); if (timer) clearInterval(timer) })

async function act(m: LocalModel, fn: () => Promise<unknown>): Promise<void> {
  if (pending.value.has(m.id)) return
  pending.value = new Set(pending.value).add(m.id)
  try { await guard(fn) } finally {
    const next = new Set(pending.value); next.delete(m.id); pending.value = next
    await load()
  }
}
const install = (m: LocalModel) => act(m, () => api.installModel(m.id))
const cancel = (m: LocalModel) => act(m, () => api.cancelModel(m.id))
const remove = (m: LocalModel) => { if (confirm(t('lm_deleteConfirm'))) void act(m, () => api.deleteModel(m.id)) }

const groups = computed(() => [
  { role: 'stt' as const, title: t('lm_stt'), items: byRole(models.value, 'stt') },
  { role: 'translate' as const, title: t('lm_translate'), items: byRole(models.value, 'translate') },
])
const langs = (m: LocalModel) => (m.languages.includes('*') ? t('lm_all') : m.languages.map((l) => (l === 'fa' ? t('persian') : l === 'en' ? t('english') : l)).join(' · '))
const hostOf = (url: string) => { try { return new URL(url).hostname } catch { return url } }
const ramGb = (mb: number) => `${(mb / 1024).toFixed(1)} GB`
const hw = computed(() => data.value?.hardware)
</script>

<template>
  <div class="models" data-testid="models-card">
    <p class="muted small hint">{{ t('lm_hint') }}</p>
    <div v-if="hw" class="chips" data-testid="hardware">
      <span v-if="hw.ram_mb" class="chip">{{ t('lm_ram') }}: <b dir="ltr">{{ ramGb(hw.ram_mb) }}</b></span>
      <span class="chip">{{ t('lm_gpu') }}: <b dir="ltr">{{ hw.gpu_name ? `${hw.gpu_name} · ${ramGb(hw.vram_mb)}` : t('lm_noGpu') }}</b></span>
      <span v-if="data" class="chip">{{ t('lm_free') }}: <b dir="ltr">{{ formatBytes(data.disk_free) }}</b></span>
    </div>
    <p v-if="!data && loadFailed" class="small error" data-testid="load-failed">{{ t('err_server') }} <Button size="sm" icon="refresh" @click="load">{{ t('retry') }}</Button></p>
    <div v-else-if="!data" class="skel" style="height:8rem" />
    <template v-else>
      <section v-for="g in groups" :key="g.role" class="group">
        <h3>{{ g.title }}</h3>
        <article v-for="m in g.items" :key="m.id" class="model" :class="m.state" :data-testid="`model-${m.id}`">
          <header>
            <b class="name" dir="ltr">{{ m.name }}</b>
            <span v-if="m.recommended" class="badge rec" data-testid="badge-recommended">{{ t('lm_recommended') }}</span>
            <span v-else-if="!m.fits" class="badge warn" data-testid="badge-heavy">{{ t('lm_tooBig') }}</span>
            <span v-if="m.state === 'installed'" class="badge ok">{{ t('lm_installed') }}</span>
          </header>
          <p class="desc">{{ t('lm_desc_' + m.id) }}</p>
          <dl class="facts">
            <div><dt>{{ t('lm_size') }}</dt><dd dir="ltr">{{ formatBytes(m.size) }}</dd></div>
            <div><dt>{{ t('lm_needRam') }}</dt><dd dir="ltr">{{ ramGb(m.ram_mb) }}</dd></div>
            <div><dt>{{ t('lm_langs') }}</dt><dd>{{ langs(m) }}</dd></div>
            <div><dt>{{ t('lm_licence') }}</dt><dd><a :href="m.licence_url" target="_blank" rel="noopener noreferrer" dir="ltr" @click="onExternalClick($event, m.licence_url)">{{ m.licence }}</a></dd></div>
            <div><dt>{{ t('lm_source') }}</dt><dd><a :href="m.source_url" target="_blank" rel="noopener noreferrer" dir="ltr" @click="onExternalClick($event, m.source_url)">{{ hostOf(m.source_url) }}</a></dd></div>
          </dl>
          <p v-if="m.attribution" class="small muted notice" dir="ltr" data-testid="attribution">{{ m.attribution }}</p>
          <p v-if="m.notice === 'gemma'" class="small muted notice" dir="ltr" data-testid="gemma-notice">{{ t('lm_gemmaNotice') }}
            <a href="https://ai.google.dev/gemma/prohibited_use_policy" target="_blank" rel="noopener noreferrer" @click="onExternalClick($event, 'https://ai.google.dev/gemma/prohibited_use_policy')">{{ t('lm_gemmaPolicy') }}</a></p>

          <div v-if="m.state === 'downloading'" class="progress" data-testid="progress">
            <div class="bar" role="progressbar" :aria-valuenow="Math.round(progressOf(m) * 100)" aria-valuemin="0" aria-valuemax="100"><i :style="{ width: progressOf(m) * 100 + '%' }" /></div>
            <small class="muted" dir="ltr">{{ Math.round(progressOf(m) * 100) }}% · {{ formatBytes(m.bytes_done) }} / {{ formatBytes(m.bytes_total) }}<template v-if="m.speed_bps"> · {{ formatSpeed(m.speed_bps) }}</template><template v-if="formatEta(m.eta_s)"> · {{ formatEta(m.eta_s) }} {{ t('lm_left') }}</template></small>
          </div>
          <p v-if="m.state === 'failed'" class="small error" data-testid="model-error">{{ t(errorKey(m.error)) }}</p>

          <footer class="actions">
            <Button v-if="m.state === 'downloading'" size="sm" icon="stop" :disabled="m.cancelling || pending.has(m.id)" @click="cancel(m)">{{ m.cancelling ? t('lm_cancelling') : t('lm_cancel') }}</Button>
            <Button v-else-if="m.state === 'installed'" size="sm" variant="ghost" icon="delete" :disabled="pending.has(m.id)" @click="remove(m)">{{ t('lm_delete') }}</Button>
            <Button v-else variant="primary" size="sm" icon="download" :loading="pending.has(m.id)" @click="install(m)">{{ m.state === 'failed' ? t('lm_retry') : t('lm_install') }}</Button>
          </footer>
        </article>
      </section>
    </template>
  </div>
</template>

<style scoped>
.hint { margin: 0 0 .7rem; }
.chips { display: flex; flex-wrap: wrap; gap: .5rem; margin-bottom: 1rem; }
.chip { display: inline-flex; gap: .35rem; padding: .25rem .75rem; border-radius: 99px; background: var(--surface-2); border: 1px solid var(--line-soft); color: var(--muted); font-size: var(--fs-xs); }
.chip b { color: var(--text); font-weight: 600; }
.group + .group { margin-top: 1.2rem; }
.group h3 { font-size: var(--fs-sm); font-weight: 700; margin: 0 0 .6rem; color: var(--muted); }
.model { display: grid; gap: .55rem; padding: .95rem 1rem; margin-bottom: .7rem; border-radius: var(--r-lg); background: var(--surface-2); border: 1px solid var(--line-soft); transition: border-color var(--dur-1); }
.model.installed { border-color: var(--ok); }
.model header { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; }
.name { font-size: 1rem; }
.badge { padding: .1rem .55rem; border-radius: 99px; font-size: var(--fs-xs); border: 1px solid var(--line); }
.badge.rec { color: var(--on-cta); background: var(--cta); border-color: transparent; font-weight: 700; }
.badge.warn { color: var(--danger); border-color: var(--danger); }
.badge.ok { color: var(--ok); border-color: var(--ok); }
.desc { margin: 0; color: var(--muted); font-size: var(--fs-sm); }
.facts { display: flex; flex-wrap: wrap; gap: .35rem 1.4rem; margin: 0; font-size: var(--fs-sm); }
.facts div { display: flex; gap: .35rem; }
.facts dt { color: var(--muted); } .facts dd { margin: 0; }
.notice { margin: 0; }
.progress { display: grid; gap: .3rem; }
.bar { height: 7px; border-radius: 99px; background: var(--line); overflow: hidden; }
.bar i { display: block; height: 100%; background: var(--cta); border-radius: inherit; transition: width .4s linear; }
.actions { display: flex; gap: .5rem; justify-content: flex-end; }
@media (prefers-reduced-motion: reduce) { .bar i { transition: none; } }
</style>
