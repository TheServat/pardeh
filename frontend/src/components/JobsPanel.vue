<script setup lang="ts">
import { jobErrorText, llmCode } from '../toasts'
import { missingModelId } from '../lib/localModels'
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { t } from '../i18n'
import type { MenuItem } from '../lib/menu'
import type { Job } from '../types'
import Button from './Button.vue'
import JobPipeline from './JobPipeline.vue'
import Menu from './Menu.vue'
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
const router = useRouter()
const rowItems = (j: Job): MenuItem[] => [
  { id: 'cancel', label: t('cancel'), icon: 'stop', disabled: !(j.status === 'queued' || j.status === 'running') },
  { id: 'retry', label: t('retry'), icon: 'refresh', disabled: !(j.status === 'failed' || j.status === 'cancelled') },
  { id: 'open', label: t('menu_openVideo'), icon: 'video', disabled: typeof j.payload?.video_id !== 'number', separatorBefore: true },
]
function onRow(j: Job, id: string): void {
  if (id === 'cancel') void act(() => api.cancelJob(j.id))
  else if (id === 'retry') void act(() => api.retryJob(j.id))
  else if (id === 'open') { open.value = false; void router.push(`/watch/${j.payload.video_id}`) }
}
const R = 15; const C = 2 * Math.PI * R
const dash = (p: number) => `${C * Math.min(Math.max(p, 0), 1)} ${C}`
</script>

<template>
  <div class="tray" data-testid="jobs-panel">
    <Button v-if="!open && active.length" class="tray-pill" @click="open = true">
      <svg viewBox="0 0 36 36" width="26" height="26" class="ring"><circle cx="18" cy="18" :r="R" class="ring-bg" /><circle cx="18" cy="18" :r="R" class="ring-fg" :stroke-dasharray="dash(overall)" /></svg>
      {{ active.length }} {{ t('jobs') }}
    </Button>
    <aside v-if="open" class="tray-card">
      <div class="row">
        <strong class="grow">{{ t('jobs') }}</strong>
        <Button variant="ghost" size="sm" icon="delete" @click="act(api.clearJobs)">{{ t('clearFinished') }}</Button>
        <Button variant="ghost" size="sm" round icon="close" :label="t('close')" @click="open = false" />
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
            <JobPipeline :kind="j.kind" :status="j.status" :progress="j.progress" />
            <div class="muted small">{{ t('kind_' + j.kind) }} · {{ t('status_' + j.status) }}</div>
            <div v-if="j.message" class="small" :class="j.status === 'failed' ? 'error' : 'muted'">
              {{ show(j.message) }}
 <Button v-if="missingModelId(j.message)" variant="primary" size="sm" icon="download" to="/settings#set-models" @click="open = false">{{ t('lm_installNow') }}</Button>
              <Button v-if="j.message.includes('needs_cookies')" variant="primary" size="sm" icon="cookies" to="/settings#cookies-card" @click="open = false">{{ t('setCookies') }}</Button>
            </div>
          </div>
          <Menu :items="rowItems(j)" :label="t('menu_more')" size="sm" @select="onRow(j, $event)" />
        </li>
      </ul>
    </aside>
  </div>
</template>
