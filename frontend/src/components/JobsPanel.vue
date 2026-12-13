<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { jobs } from '../stores'

defineEmits<{ close: [] }>()
const list = computed(() => [...jobs.values()].sort((a, b) => b.id - a.id))
const show = (m: string) => {
  const key = ['needs_cookies', 'timeout'].find((k) => m.includes(k))
  return key ? t('err_' + key) : m
}
const pct = (p: number) => Math.round(p * 100)
const act = (fn: () => Promise<unknown>) => fn().catch(() => undefined)
</script>

<template>
  <aside class="drawer" data-testid="jobs-panel">
    <div class="row">
      <h2 class="grow" style="margin:0">{{ t('jobs') }}</h2>
      <button @click="act(api.clearJobs)">{{ t('clearFinished') }}</button>
      <button @click="$emit('close')">✕</button>
    </div>
    <p v-if="!list.length" class="muted">{{ t('noJobs') }}</p>
    <div v-for="j in list" :key="j.id" class="job">
      <div class="row">
        <strong class="grow">{{ t('kind_' + j.kind) }}</strong>
        <span :class="{ error: j.status === 'failed', ok: j.status === 'done' }">{{ t('status_' + j.status) }}</span>
      </div>
      <div class="muted" style="overflow-wrap:anywhere;font-size:.85rem">{{ j.title }}</div>
      <div v-if="j.status === 'running' || j.status === 'queued'" class="bar"><i :style="{ width: pct(j.progress) + '%' }" /></div>
      <div v-if="j.message" class="muted" :class="{ error: j.status === 'failed' }" style="font-size:.8rem">
        {{ show(j.message) }}
        <router-link v-if="j.message.includes('needs_cookies')" to="/settings#cookies-card" @click="$emit('close')"><button type="button" class="primary">{{ t('setCookies') }}</button></router-link>
      </div>
      <div class="row">
        <button v-if="j.status === 'queued' || j.status === 'running'" @click="act(() => api.cancelJob(j.id))">{{ t('cancel') }}</button>
        <button v-if="j.status === 'failed' || j.status === 'cancelled'" @click="act(() => api.retryJob(j.id))">{{ t('retry') }}</button>
        <span v-if="j.status === 'running'" class="muted">{{ pct(j.progress) }}%</span>
      </div>
    </div>
  </aside>
</template>
