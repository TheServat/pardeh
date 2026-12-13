<script setup lang="ts">
import { jobErrorText, llmCode } from '../toasts'
import { computed } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { jobs } from '../stores'

const open = defineModel<boolean>('open', { default: false })
const list = computed(() => [...jobs.values()].sort((a, b) => b.id - a.id))
const active = computed(() => list.value.filter((j) => j.status === 'queued' || j.status === 'running'))
const overall = computed(() => (active.value.length ? active.value.reduce((n, j) => n + j.progress, 0) / active.value.length : 0))
const pct = (p: number) => Math.round(p * 100)
const show = (m: string) => {
  const key = ['needs_cookies', 'timeout', 'google_unavailable', 'ollama_model_missing'].find((k) => m.includes(k))
  return key ? t('err_' + key) : llmCode(m) ? jobErrorText(m) : m
}
const act = (fn: () => Promise<unknown>) => fn().catch(() => undefined)
const R = 15; const C = 2 * Math.PI * R
const dash = (p: number) => `${C * Math.min(Math.max(p, 0), 1)} ${C}`
</script>

<template>
  <div class="tray" data-testid="jobs-panel">
    <button v-if="!open && active.length" class="tray-pill" @click="open = true">
      <svg viewBox="0 0 36 36" width="26" height="26" class="ring"><circle cx="18" cy="18" :r="R" class="ring-bg" /><circle cx="18" cy="18" :r="R" class="ring-fg" :stroke-dasharray="dash(overall)" /></svg>
      {{ active.length }} {{ t('jobs') }}
    </button>
    <aside v-if="open" class="tray-card">
      <div class="row">
        <strong class="grow">{{ t('jobs') }}</strong>
        <button class="ghost" @click="act(api.clearJobs)">{{ t('clearFinished') }}</button>
        <button class="ghost" :aria-label="t('close')" @click="open = false">✕</button>
      </div>
      <p v-if="!list.length" class="muted">{{ t('noJobs') }}</p>
      <ul>
        <li v-for="j in list" :key="j.id" class="tray-job" :class="j.status">
          <svg viewBox="0 0 36 36" width="34" height="34" class="ring">
            <circle cx="18" cy="18" :r="R" class="ring-bg" />
            <circle cx="18" cy="18" :r="R" class="ring-fg" :stroke-dasharray="dash(j.status === 'done' ? 1 : j.progress)" />
            <text x="18" y="22" text-anchor="middle" class="ring-text">{{ j.status === 'done' ? '✓' : j.status === 'failed' ? '!' : pct(j.progress) }}</text>
          </svg>
          <div class="tj-body">
            <div class="tj-title">{{ j.title || t('kind_' + j.kind) }}</div>
            <div class="muted small">{{ t('kind_' + j.kind) }} · {{ t('status_' + j.status) }}</div>
            <div v-if="j.message" class="small" :class="j.status === 'failed' ? 'error' : 'muted'">
              {{ show(j.message) }}
              <router-link v-if="j.message.includes('needs_cookies')" to="/settings#cookies-card" @click="open = false"><button type="button" class="primary">{{ t('setCookies') }}</button></router-link>
            </div>
          </div>
          <button v-if="j.status === 'queued' || j.status === 'running'" class="ghost" @click="act(() => api.cancelJob(j.id))">{{ t('cancel') }}</button>
          <button v-if="j.status === 'failed' || j.status === 'cancelled'" class="ghost" @click="act(() => api.retryJob(j.id))">{{ t('retry') }}</button>
        </li>
      </ul>
    </aside>
  </div>
</template>
