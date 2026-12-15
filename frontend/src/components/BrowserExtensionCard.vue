<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api } from '../api'
import { quietError, toastError } from '../toasts'
import { t } from '../i18n'
import { formatWhen } from '../lib/dates'
import { copyTarget, installMode, linkState, pickBrowser, type ExtInfo } from '../lib/browserExt'

const info = ref<ExtInfo | null>(null)
const chosen = ref('')
const token = ref('')
const note = ref('')
const busy = ref(false)
const waiting = ref(false)
let seq = 0  // a slow answer must not overwrite a newer one
let timer: ReturnType<typeof setInterval> | undefined
let stopAt = 0

const browser = computed(() => (info.value ? pickBrowser(info.value, chosen.value) : null))
const mode = computed(() => (info.value ? installMode(info.value, browser.value) : 'missing'))
const state = computed(() => (info.value ? linkState(info.value.link) : 'none'))
const isFirefox = computed(() => browser.value?.kind === 'firefox')
const fill = (key: string, b = browser.value?.name ?? '') => t(key).replace(/\{b\}/g, b)

async function refresh(): Promise<void> {
  const mine = ++seq
  const data = await api.extensionInfo()
  if (mine !== seq) return
  info.value = data
  if (!data.browsers.some((b) => b.id === chosen.value)) chosen.value = data.browsers[0]?.id ?? ''  // the select always shows a real choice
}
function poll(): void {
  waiting.value = true; stopAt = Date.now() + 180_000
  clearInterval(timer)
  timer = setInterval(() => {
    if (Date.now() > stopAt) { stop(); return }
    void refresh().catch(quietError)
  }, 3000)
}
function stop(): void { waiting.value = false; clearInterval(timer); timer = undefined }
onMounted(() => { void refresh().catch(quietError); void api.pairingToken().then((r) => { token.value = r.token }).catch(quietError) })
onUnmounted(() => { stop(); seq++ })  // lifecycle: no polling or late answer after the section is gone

async function act(fn: () => Promise<void>): Promise<void> {
  note.value = ''; busy.value = true
  try { await fn() } catch (e) { toastError(e) } finally { busy.value = false }
}
const openOneClick = () => act(() => api.extensionOpen(browser.value?.id ?? '', mode.value === 'store' ? 'store' : 'xpi'))
const reveal = () => act(() => api.extensionReveal())
const openExtPage = () => act(() => api.extensionOpen(browser.value?.id ?? '', 'extensions'))
const connect = () => act(async () => {
  const r = await api.extensionPair(browser.value?.id ?? '')
  if (!r.opened && r.url) window.open(r.url, '_blank', 'noopener,noreferrer')
  note.value = t('ext_connecting'); poll()
})
async function copyPage(): Promise<void> {
  try { await navigator.clipboard.writeText(copyTarget(browser.value)); note.value = t('ext_copied') } catch (e) { toastError(e) }
}
const rotate = () => api.rotateToken().then((r) => { token.value = r.token; void refresh() }).catch(toastError)
</script>

<template>
  <div class="ext" data-testid="ext-card">
    <h3>{{ t('ext_title') }}</h3>
    <p class="muted">{{ t('ext_hint') }}</p>

    <p :class="state === 'none' ? 'muted' : 'ok'" data-testid="ext-status">
      {{ state === 'sent' && info ? fill('ext_stSent').replace('{t}', formatWhen(info.link.last_cookies_at)) : state === 'paired' ? t('ext_stPaired') : t('ext_stNone') }}
    </p>

    <template v-if="info">
      <p v-if="!info.desktop" class="muted" data-testid="ext-web">{{ t('ext_notDesktop') }}</p>
      <template v-else>
        <p v-if="!info.browsers.length" class="error" data-testid="ext-nobrowser">{{ t('ext_noBrowser') }}</p>
        <div v-else class="row">
          <label for="ext-browser">{{ t('ext_browser') }}</label>
          <select id="ext-browser" v-model="chosen" data-testid="ext-browser">
            <option v-for="b in info.browsers" :key="b.id" :value="b.id">{{ b.name }}</option>
          </select>
        </div>

        <p v-if="mode === 'missing'" class="error" data-testid="ext-missing">{{ t('ext_missing') }}</p>

        <div v-else-if="mode === 'store' || mode === 'xpi'" class="row" data-testid="ext-oneclick">
          <button type="button" class="primary" :disabled="busy" @click="openOneClick">{{ fill(mode === 'store' ? 'ext_storeOpen' : 'ext_xpiOpen') }}</button>
        </div>

        <div v-else-if="browser || info.browsers.length === 0" data-testid="ext-manual-steps">
          <ol class="muted steps">
            <li>{{ t('ext_s1') }}</li>
            <li>{{ fill('ext_s2') }}</li>
            <li>{{ isFirefox ? t('ext_s3f') : t('ext_s3c') }} <bdi dir="ltr" class="path" data-testid="ext-path">{{ info.path }}</bdi></li>
            <li>{{ t('ext_s4') }}</li>
          </ol>
          <p v-if="isFirefox" class="muted small">{{ t('ext_fxTemp') }}</p>
          <div class="row">
            <button type="button" class="primary" :disabled="busy" data-testid="ext-reveal" @click="reveal">{{ t('ext_openFolder') }}</button>
            <button type="button" :disabled="busy" data-testid="ext-copy" @click="copyPage">{{ t('ext_copyPage') }}</button>
            <button v-if="browser" type="button" :disabled="busy" data-testid="ext-launch" @click="openExtPage">{{ fill('ext_openBrowser') }}</button>
          </div>
        </div>

        <div class="row connect">
          <button type="button" class="primary" :disabled="busy" data-testid="ext-connect" @click="connect">{{ t('ext_connect') }}</button>
          <span class="muted small">{{ t('ext_connectHint') }}</span>
        </div>
      </template>
    </template>
    <p v-if="note" class="ok" data-testid="ext-note">{{ note }}</p>

    <details class="manual">
      <summary>{{ t('ext_manual') }}</summary>
      <p class="muted small">{{ t('ext_manualHint') }}</p>
      <div class="row">
        <input :value="token" readonly dir="ltr" class="grow" :aria-label="t('pairingToken')" />
        <button type="button" @click="rotate">{{ t('rotate') }}</button>
      </div>
    </details>
  </div>
</template>

<style scoped>
.ext { display: grid; gap: .75rem; }
.ext > * { margin: 0; }
.ext > div { display: grid; gap: .75rem; }
.ext > div.row { display: flex; }
.steps { padding-inline-start: 1.3rem; display: grid; gap: .35rem; margin: 0; }
.path { display: block; margin-top: .3rem; padding: .35rem .6rem; border-radius: 8px; background: var(--surface-2); border: 1px solid var(--line); word-break: break-all; user-select: all; }
.connect { align-items: center; }
.manual summary { cursor: pointer; color: var(--muted); }
.manual .row { margin-top: .5rem; }
</style>
