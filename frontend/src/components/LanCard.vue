<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { guard, notify } from '../toasts'
import type { LanInfo } from '../types'

const info = ref<LanInfo | null>(null)
const qrKey = ref(0)  // bumps after rotation so the browser refetches the QR code
const load = () => guard(async () => { info.value = await api.lan() })
onMounted(load)
const rotate = () => guard(async () => { info.value = await api.rotateLan(); qrKey.value++ })
const copy = () => guard(async () => { await navigator.clipboard.writeText(info.value?.link ?? ''); notify('success', t('sumCopied')) })
</script>

<template>
  <div class="panel lan-card">
    <h2>{{ t('lanTitle') }}</h2>
    <p class="small muted">{{ t('lanHint') }}</p>
    <template v-if="info">
      <p v-if="info.enabled !== info.listening" class="small error">{{ t('lanRestart') }}</p>
      <div v-if="info.enabled && info.link" class="row lan-body">
        <img :src="`/api/lan/qr.svg?k=${qrKey}`" :alt="t('lanQr')" width="180" height="180" class="qr" />
        <div class="grow">
          <p class="small muted">{{ t('lanLink') }}</p>
          <code dir="ltr" class="link">{{ info.link }}</code>
          <p class="small muted">{{ t('lanAddresses') }}: <span dir="ltr">{{ info.addresses.join(' · ') }}:{{ info.port }}</span></p>
          <div class="row"><button type="button" @click="copy">{{ t('copy') }}</button><button type="button" @click="rotate">{{ t('lanRotate') }}</button></div>
        </div>
      </div>
      <p v-else class="muted">{{ t('lanOff') }}</p>
    </template>
    <p class="small muted">{{ t('pwaNote') }}</p>
  </div>
</template>

<style scoped>
.qr { background: #fff; padding: 8px; border-radius: 12px; }
.link { display: block; word-break: break-all; margin: .2rem 0 .5rem; }
</style>
