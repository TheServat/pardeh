<script setup lang="ts">
import { computed, ref } from 'vue'
import { t } from '../i18n'
import { lanFirewall as fw, manualCommand } from '../lib/lanFirewall'
import Button from './Button.vue'
import Icon from './Icon.vue'

/** Firewall status and the one-click fix, shown inside the local network card (desktop app only). */
const props = defineProps<{ port: number }>()
const confirmPublic = ref(false)
const issues = computed(() => fw.report.value?.issues ?? [])
const platform = computed(() => fw.report.value?.platform ?? 'windows')
const fillPort = (key: string): string => t(key).replace('{p}', String(props.port))
const allow = (): void => { void fw.fix(props.port, false) }
const allowPublic = (): void => { confirmPublic.value = false; void fw.fix(props.port, true) }
const afterFix = computed(() => {
  if (fw.result.value === 'applied') return fw.report.value?.status === 'ok' ? 'lanfw_applied' : 'lanfw_stillBlocked'
  return fw.result.value === 'declined' ? 'lanfw_declined' : ''
})
</script>

<template>
  <div v-if="fw.enabled" class="fw" data-testid="lanfw">
    <h3>{{ t('lanfw_title') }}</h3>
    <p v-if="!fw.report.value && fw.checking.value" class="small muted" data-testid="lanfw-checking">{{ t('lanfw_checking') }}</p>
    <p v-else-if="fw.report.value?.status === 'ok'" class="small ok" data-testid="lanfw-ok"><Icon name="check-circle" :size="16" /> {{ t('lanfw_ok') }}</p>
    <p v-else-if="fw.report.value?.status === 'unknown'" class="small muted" data-testid="lanfw-unknown">{{ t('lanfw_unknown') }}</p>
    <ul v-if="issues.length" class="issues" data-testid="lanfw-issues">
      <li v-for="i in issues" :key="i" :data-issue="i"><Icon name="warning" :size="16" /> <span>{{ t('lanfw_i_' + i) }}</span></li>
    </ul>

    <div v-if="fw.blocked.value && fw.report.value?.can_fix" class="actions">
      <template v-if="fw.publicNetwork.value">
        <p class="small muted">{{ t('lanfw_publicHow') }}</p>
        <div class="row">
          <Button variant="primary" icon="external" data-testid="lanfw-network-settings" @click="fw.openNetworkSettings()">{{ t('lanfw_publicOpen') }}</Button>
          <Button :loading="fw.fixing.value" data-testid="lanfw-allow" @click="allow">{{ t('lanfw_allow') }}</Button>
          <Button v-if="!confirmPublic" variant="ghost" data-testid="lanfw-public" @click="confirmPublic = true">{{ t('lanfw_publicAllow') }}</Button>
        </div>
        <div v-if="confirmPublic" class="warn" role="alert" data-testid="lanfw-public-warning">
          <p class="small">{{ t('lanfw_publicWarn') }}</p>
          <Button variant="danger" size="sm" :loading="fw.fixing.value" data-testid="lanfw-public-confirm" @click="allowPublic">{{ t('lanfw_publicAllow') }}</Button>
        </div>
      </template>
      <Button v-else variant="primary" icon="check" :loading="fw.fixing.value" data-testid="lanfw-allow" @click="allow">{{ fw.fixing.value ? t('lanfw_allowing') : t('lanfw_allow') }}</Button>
    </div>

    <p v-if="afterFix" class="small" :class="fw.result.value === 'applied' && fw.report.value?.status === 'ok' ? 'ok' : 'error'" role="status" data-testid="lanfw-result">{{ t(afterFix) }}</p>
    <p v-if="fw.result.value === 'failed'" class="small error" role="alert" data-testid="lanfw-failed">{{ t('lanfw_failed') }}: <span dir="ltr">{{ fw.failure.value }}</span></p>

    <div v-if="fw.manual.value" class="manual" data-testid="lanfw-manual">
      <strong class="small">{{ t('lanfw_manualTitle') }}</strong>
      <template v-if="platform === 'windows'">
        <p class="small">{{ t('lanfw_manualWin1') }}</p>
        <p class="small">{{ t('lanfw_manualWin2') }}</p>
        <code dir="ltr" class="cmd">{{ manualCommand(port) }}</code>
        <p class="small muted">{{ t('lanfw_manualWin3') }}</p>
      </template>
      <p v-else-if="platform === 'macos'" class="small">{{ t('lanfw_manualMac') }}</p>
      <p v-else class="small" dir="auto">{{ fillPort('lanfw_manualLinux') }}</p>
    </div>

    <div class="row foot">
      <Button size="sm" variant="ghost" icon="refresh" :loading="fw.checking.value" data-testid="lanfw-recheck" @click="fw.check(port)">{{ t('lanfw_recheck') }}</Button>
    </div>
    <p class="small muted">{{ t('lanfw_testHint') }}</p>
  </div>
</template>

<style scoped>
.fw { margin-top: 1rem; padding-top: .8rem; border-top: 1px solid var(--border, rgba(127, 127, 127, .25)); }
.fw h3 { margin: 0 0 .4rem; font-size: 1rem; }
.issues { list-style: none; margin: .4rem 0; padding: 0; display: grid; gap: .35rem; }
.issues li { display: flex; gap: .5rem; align-items: flex-start; font-size: .9rem; }
.ok { color: var(--success, #3fa66b); display: flex; gap: .4rem; align-items: center; }
.actions { margin: .6rem 0; }
.warn { margin-top: .6rem; padding: .6rem .8rem; border-radius: var(--r-lg); background: var(--danger-bg); border: 1px solid var(--danger); }
.manual { margin: .7rem 0; padding: .6rem .8rem; border-radius: var(--r-lg); background: var(--surface-2, rgba(127, 127, 127, .1)); }
.cmd { display: block; word-break: break-all; margin: .3rem 0; user-select: all; }
.foot { margin-top: .5rem; }
</style>
