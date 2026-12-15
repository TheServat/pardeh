<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import OfflineNote from '../components/OfflineNote.vue'
import { engineRecoveries, internet, internetRecoveries } from '../lib/connection'
import { guard, quietError } from '../toasts'
import { onJobFinished } from '../stores'
import type { Subscription } from '../types'

const subs = ref<Subscription[]>([])
const form = ref({ url: '', max_height: 720, auto_subs: true, translate: false, backfill: 3 })
const busy = ref(false)
async function load(): Promise<void> { try { subs.value = await api.subscriptions() } catch (e) { quietError(e) } }  // background load: the status icon explains, the list stays
onMounted(load)
watch([engineRecoveries, internetRecoveries], () => { void load() })  // retry by itself when the engine or the internet is back
const off = onJobFinished(() => { void load() })  // refresh "last checked" when a check job finishes
onBeforeUnmount(off)

async function add(): Promise<void> {
  if (busy.value || !form.value.url.trim()) return  // double submit guard
  busy.value = true
  try {
    await guard(async () => { await api.addSubscription({ ...form.value, url: form.value.url.trim() }); form.value.url = ''; await load() }, t('subAdded'))
  } finally { busy.value = false }
}
const toggle = (s: Subscription) => guard(async () => { await api.patchSubscription(s.id, { paused: !s.paused }); await load() })
const check = (s: Subscription) => guard(async () => { await api.checkSubscription(s.id) }, t('queued'))
const remove = (s: Subscription) => guard(async () => { if (confirm(t('subDeleteConfirm'))) { await api.deleteSubscription(s.id); await load() } })
const when = (epoch: number | null) => (epoch ? new Date(epoch * 1000).toLocaleString() : '')
</script>

<template>
  <div class="subs-page">
    <h1>{{ t('subscriptions') }}</h1>
    <form class="panel form" @submit.prevent="add">
      <h2 style="grid-column:1/-1">{{ t('subNew') }}</h2>
      <label>{{ t('subUrl') }}</label><input v-model="form.url" dir="ltr" placeholder="https://www.youtube.com/@channel" />
      <label>{{ t('maxHeight') }}</label>
      <select v-model.number="form.max_height"><option v-for="h in [360, 480, 720, 1080, 1440, 2160]" :key="h" :value="h">{{ h }}p</option></select>
      <label>{{ t('subAutoSubs') }}</label><input v-model="form.auto_subs" type="checkbox" />
      <label>{{ t('subTranslate') }}</label><input v-model="form.translate" type="checkbox" />
      <label>{{ t('subBackfill') }}</label><input v-model.number="form.backfill" type="number" min="0" max="50" />
      <span /><span><button class="primary" :disabled="busy || !form.url.trim() || internet === 'offline'">{{ t('subFollow') }}</button></span>
    </form>
    <OfflineNote />
    <p class="small muted">{{ t('subIntervalNote') }}</p>
    <p v-if="!subs.length" class="muted">{{ t('subEmpty') }}</p>
    <ul class="sublist">
      <li v-for="s in subs" :key="s.id" class="panel sub" :class="{ paused: s.paused }">
        <div class="row">
          <strong class="grow">{{ s.title || s.url }}</strong>
          <span class="chip plain">{{ s.kind === 'channel' ? t('subChannel') : t('subPlaylist') }}</span>
          <span v-if="s.paused" class="chip">{{ t('subPaused') }}</span>
        </div>
        <p class="small muted" dir="ltr">{{ s.url }} · {{ s.max_height }}p</p>
        <p class="small muted">{{ t('subLast') }}: {{ when(s.last_checked_at) || t('subNever') }}<template v-if="!s.paused && s.next_check_at"> · {{ t('subNext') }}: {{ when(s.next_check_at) }}</template></p>
        <p v-if="s.last_error" class="small error">
          <template v-if="s.last_error.includes('needs_cookies')">{{ t('subErrCookies') }} <router-link to="/settings#cookies-card"><button type="button" class="primary">{{ t('setCookies') }}</button></router-link></template>
          <template v-else>{{ t('subErrOther') }}: {{ s.last_error }}</template>
        </p>
        <div class="row">
          <button type="button" @click="toggle(s)">{{ s.paused ? t('subResume') : t('subPause') }}</button>
          <button type="button" :disabled="s.paused" @click="check(s)">{{ t('subCheck') }}</button>
          <button type="button" class="danger" @click="remove(s)">{{ t('delete') }}</button>
        </div>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.subs-page { display: grid; gap: .8rem; padding-top: .5rem; }
.sublist { list-style: none; padding: 0; margin: 0; }
.sub.paused { opacity: .7; }
</style>
