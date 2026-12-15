<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { req } from '../api'
import BarChart from '../components/BarChart.vue'
import BrandLoader from '../components/BrandLoader.vue'
import { locale, t } from '../i18n'
import { formatDuration } from '../lib/chart'
import { toastError } from '../toasts'
import type { Stats } from '../types'

const stats = ref<Stats | null>(null)
let ctl: AbortController | null = null
const nf = computed(() => new Intl.NumberFormat(locale.value === 'fa' ? 'fa-IR' : 'en'))
const num = (n: number): string => nf.value.format(n)
const dur = (s: number): string => (s <= 0 ? num(0) + ' ' + t('st_min') : formatDuration(s).replace('h', t('st_h')).replace('m', t('st_min')).replace(/\d+/g, (d) => num(Number(d))))
const dayFmt = computed(() => new Intl.DateTimeFormat(locale.value === 'fa' ? 'fa-IR' : 'en', { month: 'short', day: 'numeric' }))
const labels = computed(() => (stats.value?.watch_days ?? []).map((d) => dayFmt.value.format(new Date(d.day + 'T12:00:00'))))
const values = computed(() => (stats.value?.watch_days ?? []).map((d) => Math.round(d.seconds / 60)))
const last30 = computed(() => (stats.value?.watch_days ?? []).reduce((a, d) => a + d.seconds, 0))
const sourceName = (s: Stats['top_sources'][number]): string => (s.kind === 'local' ? t('localFile') : s.name)

onMounted(async () => {
  ctl = new AbortController()
  try { const r = await req<Stats>('GET', '/stats', undefined, ctl.signal); if (!ctl.signal.aborted) stats.value = r } catch (e) { if ((e as Error).name !== 'AbortError') toastError(e) }
})
onBeforeUnmount(() => ctl?.abort())
</script>

<template>
  <div class="stats">
    <h1>{{ t('st_title') }}</h1>
    <BrandLoader v-if="!stats" :label="t('loading')" />
    <template v-else>
      <section class="tiles">
        <div class="tile"><strong>{{ dur(last30) }}</strong><span class="muted small">{{ t('st_watch30') }}</span></div>
        <div class="tile"><strong>{{ num(stats.words.saved_total) }}</strong><span class="muted small">{{ t('st_saved') }} ({{ num(stats.words.saved_recent) }} {{ t('st_last30') }})</span></div>
        <div class="tile"><strong>{{ num(stats.reviews.total) }}</strong><span class="muted small">{{ t('st_reviewed') }} ({{ num(stats.reviews.recent) }} {{ t('st_last30') }})</span></div>
        <div class="tile"><strong data-testid="streak">{{ num(stats.reviews.streak_days) }}</strong><span class="muted small">{{ t('st_streak') }}</span></div>
        <div class="tile"><strong>{{ num(stats.words.known) }}</strong><span class="muted small">{{ t('st_known') }}</span></div>
      </section>

      <section class="card-s">
        <h2>{{ t('st_perDay') }}</h2>
        <BarChart :title="t('st_perDay')" :labels="labels" :values="values" :value-label="t('st_minutes')" :day-label="t('st_day')" :format="(v) => num(v) + ' ' + t('st_min')" />
      </section>

      <section class="card-s">
        <h2>{{ t('st_sources') }}</h2>
        <p v-if="!stats.top_sources.length" class="muted">{{ t('st_noSources') }}</p>
        <table v-else class="sources">
          <thead><tr><th scope="col">{{ t('st_source') }}</th><th scope="col">{{ t('st_videos') }}</th><th scope="col">{{ t('st_time') }}</th></tr></thead>
          <tbody><tr v-for="s in stats.top_sources" :key="s.name"><th scope="row">{{ sourceName(s) }}</th><td>{{ num(s.videos) }}</td><td>{{ dur(s.seconds) }}</td></tr></tbody>
        </table>
      </section>
    </template>
  </div>
</template>
