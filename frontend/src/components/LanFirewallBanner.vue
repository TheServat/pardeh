<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { lanFirewall as fw } from '../lib/lanFirewall'
import Button from './Button.vue'
import Icon from './Icon.vue'

/** Non-blocking notice: local network access is on, but the computer's firewall would stop a phone. Desktop app only. */
let alive = true
onBeforeUnmount(() => { alive = false })
onMounted(async () => {
  if (!fw.enabled) return
  try {
    const info = await api.lan()
    if (alive && info.enabled && info.listening) await fw.check(info.port)  // a stopped listener is explained in Settings, not here
  } catch { /* engine not reachable: the connection banner covers it */ }
})
</script>

<template>
  <div v-if="fw.enabled && fw.blocked.value && !fw.dismissed.value" class="fw-banner" role="status" data-testid="lanfw-banner">
    <Icon name="wifi-off" :size="18" />
    <div class="grow"><strong>{{ t('lanfw_bannerTitle') }}</strong><p class="muted small">{{ t('lanfw_bannerBody') }}</p></div>
    <Button v-if="fw.report.value?.can_fix && !fw.publicNetwork.value" size="sm" variant="primary" :loading="fw.fixing.value" data-testid="lanfw-banner-allow"
      @click="fw.fix(fw.report.value.port)">{{ t('lanfw_allow') }}</Button>
    <Button size="sm" to="/settings#set-devices" data-testid="lanfw-banner-details">{{ t('lanfw_details') }}</Button>
    <Button size="sm" variant="ghost" data-testid="lanfw-banner-dismiss" @click="fw.dismissed.value = true">{{ t('lanfw_dismiss') }}</Button>
  </div>
</template>

<style scoped>
.fw-banner { display: flex; align-items: center; gap: .8rem; margin-top: 1rem; padding: .7rem 1rem; border-radius: var(--r-lg); background: var(--amber-soft); border: 1px solid var(--amber); }
.fw-banner p { margin: 0; }
</style>
