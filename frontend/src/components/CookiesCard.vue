<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import { quietError, toastError } from '../toasts'
import { t } from '../i18n'
import { formatWhen } from '../lib/dates'
import { jobs } from '../stores'
import { onExternalClick } from '../lib/safeUrl'
import type { CookieStatus } from '../types'
import BrowserExtensionCard from './BrowserExtensionCard.vue'

const status = ref<CookieStatus>({ present: false, count: 0, updated_at: null })
const pasted = ref(''); const msg = ref(''); const err = ref(''); const busy = ref(false)
const dragging = ref(false); const offerRetry = ref(false)

async function refresh(): Promise<void> { status.value = await api.cookieStatus() }
onMounted(() => { void refresh().catch((e) => { quietError(e) }) })

async function run(fn: () => Promise<void>): Promise<void> {
  err.value = ''; msg.value = ''; busy.value = true
  try { await fn() } catch (e) { toastError(e) } finally { busy.value = false }
}
const save = (text: string) => run(async () => {
  const r = await api.uploadCookies(text)
  msg.value = `${t('saved')} (${r.count})`; pasted.value = ''; await refresh()
  offerRetry.value = [...jobs.values()].some((j) => j.status === 'failed' && j.message.includes('needs_cookies'))
})
async function onFile(f?: File): Promise<void> {
  if (!f) return
  if (f.size > 1_000_000) { err.value = t('tooLarge'); return }
  await save(await f.text())
}
const onDrop = (e: DragEvent) => { dragging.value = false; void onFile(e.dataTransfer?.files?.[0]) }
const test = () => run(async () => {
  const r = await api.testCookies()
  if (r.ok) msg.value = t('testOk')
  else err.value = r.code === 'needs_cookies' ? t('err_needs_cookies') : r.code === 'timeout' ? t('err_timeout') : (r.detail ?? t('error'))
})
const retryFailed = () => run(async () => {
  for (const j of jobs.values()) if (j.status === 'failed' && j.message.includes('needs_cookies')) await api.retryJob(j.id)
  offerRetry.value = false
})
</script>

<template>
  <div id="cookies-card" class="panel" data-testid="cookies-card">
    <h2>{{ t('youtubeCookies') }}</h2>
    <p :class="status.present ? 'ok' : 'muted'">
      {{ status.present ? `${t('cookiesStored')} (${status.count}) · ${formatWhen(status.updated_at)}` : t('cookiesNone') }}
    </p>
    <p class="error">{{ t('cookieWarn') }}</p>
    <ol class="muted">
      <li>{{ t('wizard1') }} <a href="https://www.youtube.com" target="_blank" rel="noopener noreferrer" @click="onExternalClick($event, 'https://www.youtube.com')"><button type="button">{{ t('openYoutube') }}</button></a></li>
      <li>{{ t('wizard2') }}</li>
      <li>{{ t('wizard3') }}</li>
    </ol>
    <div class="drop" :class="{ over: dragging }" data-testid="cookie-drop" @dragover.prevent="dragging = true" @dragleave="dragging = false" @drop.prevent="onDrop">
      {{ t('dropHere') }}
      <input type="file" accept=".txt,text/plain" @change="onFile(($event.target as HTMLInputElement).files?.[0])" />
    </div>
    <textarea v-model="pasted" dir="ltr" rows="4" :placeholder="t('pasteCookies')" style="width:100%;margin-top:.6rem" />
    <div class="row" style="margin-top:.6rem">
      <button type="button" class="primary" :disabled="busy || !pasted.trim()" @click="save(pasted)">{{ t('save') }}</button>
      <button type="button" :disabled="busy" @click="test">{{ t('testNow') }}</button>
      <button v-if="status.present" type="button" class="danger" :disabled="busy" @click="run(async () => { await api.deleteCookies(); await refresh() })">{{ t('deleteCookies') }}</button>
      <button v-if="offerRetry" type="button" class="primary" @click="retryFailed">{{ t('retryFailed') }}</button>
    </div>
    <p v-if="msg" class="ok">{{ msg }}</p>

    <BrowserExtensionCard class="part" />
  </div>
</template>

<style scoped>
/* Each part of the card is a block with the same gap; the divider and space keep a heading clear of the buttons above it. */
.part { margin-top: 1.4rem; padding-top: 1.2rem; border-top: 1px solid var(--line-soft); }
</style>
