<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { lanFirewall as fw } from '../lib/lanFirewall'
import { guard, notify } from '../toasts'
import type { LanInfo } from '../types'
import LanFirewallPanel from './LanFirewallPanel.vue'

const POLL_MS = 3000  // the "phone connected" indicator and the address follow the engine while this card is open
const info = ref<LanInfo | null>(null)
const qrKey = ref(0)  // bumps after rotation or a changed port so the browser refetches the QR code
let polls = 0
let timer: ReturnType<typeof setInterval> | undefined
const load = () => guard(async () => { info.value = await api.lan() })
async function poll(): Promise<void> {
  const mine = ++polls
  try {
    const next = await api.lan()
    if (mine === polls) info.value = next  // an older answer never replaces a newer one
  } catch { /* the connection banner explains an unreachable engine */ }
}
onMounted(() => { void load(); timer = setInterval(() => { void poll() }, POLL_MS); window.addEventListener('focus', recheck) })
onBeforeUnmount(() => { clearInterval(timer); window.removeEventListener('focus', recheck); polls++ })
const portKey = computed(() => (info.value && info.value.enabled ? `${info.value.port}:${info.value.listening}` : ''))
// Check the firewall when LAN access is on and the port (or whether it listens) changes; the QR must follow the actual port.
watch(portKey, (k, old) => { if (info.value?.enabled) { void fw.check(info.value.port); if (old) qrKey.value++ } else fw.reset() }, { immediate: false })
const recheck = (): void => { if (info.value?.enabled) void fw.check(info.value.port) }  // back from Windows network settings
const phoneText = computed(() => {
  const p = info.value?.phone
  if (!p) return t('lan_phoneNone')
  return p.recent ? `${t('lan_phoneOk')} (${p.address}) - ${t('lan_phoneAgo').replace('{s}', String(p.seconds_ago))}` : `${t('lan_phoneEarlier')} (${p.address})`
})
const rotate = () => guard(async () => { info.value = await api.rotateLan(); qrKey.value++ })
const copy = () => guard(async () => { await navigator.clipboard.writeText(info.value?.link ?? ''); notify('success', t('sumCopied')) })
</script>

<template>
  <div class="panel lan-card">
    <h2>{{ t('lanTitle') }}</h2>
    <p class="small muted">{{ t('lanHint') }}</p>
    <template v-if="info">
      <p v-if="info.enabled !== info.listening && !info.bind_error" class="small error">{{ t('lanRestart') }}</p>
      <p v-if="info.enabled && info.bind_error" class="small error" role="alert" data-testid="lan-bind-error">{{ t('lan_bindFailed') }}</p>
      <p v-if="info.port_changed" class="small muted" data-testid="lan-port-changed">{{ t('lan_portChanged').replace('{p}', String(info.preferred_port)).replace('{a}', String(info.port)) }}</p>
      <div v-if="info.enabled && info.link" class="row lan-body">
        <img :src="`/api/lan/qr.svg?k=${qrKey}`" :alt="t('lanQr')" width="180" height="180" class="qr" />
        <div class="grow">
          <p class="small muted">{{ t('lanLink') }}</p>
          <code dir="ltr" class="link">{{ info.link }}</code>
          <p class="small muted">{{ t('lanAddresses') }}: <span dir="ltr">{{ info.addresses.join(' · ') }}:{{ info.port }}</span></p>
          <p class="small phone" :class="{ on: info.phone?.recent }" role="status" data-testid="lan-phone">{{ phoneText }}</p>
          <div class="row"><button type="button" @click="copy">{{ t('copy') }}</button><button type="button" @click="rotate">{{ t('lanRotate') }}</button></div>
        </div>
      </div>
      <p v-else class="muted">{{ t('lanOff') }}</p>
      <LanFirewallPanel v-if="info.enabled && info.listening" :port="info.port" />
    </template>
    <p class="small muted">{{ t('pwaNote') }}</p>
  </div>
</template>

<style scoped>
.qr { background: #fff; padding: 8px; border-radius: 12px; }
.phone.on { color: var(--success, #3fa66b); font-weight: 600; }
.link { display: block; word-break: break-all; margin: .2rem 0 .5rem; }
</style>
