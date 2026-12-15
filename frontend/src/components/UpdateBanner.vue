<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../i18n'
import { appUpdater as up } from '../lib/appUpdater'
import { percent } from '../lib/updater'
import Button from './Button.vue'
import ConfirmDialog from './ConfirmDialog.vue'
import Icon from './Icon.vue'

/** Calm notice for a new version. Never blocks the page; only things the user can act on appear here. */
const version = computed(() => up.info.value?.version ?? '')
const fill = (key: string): string => t(key).replace('{v}', version.value)
const pct = computed(() => percent(up.snapshot.value))
const failureText = computed(() => {
  const f = up.failure.value
  if (!f) return ''
  return f.kind === 'signature' ? t('up_signatureFailed') : f.stage === 'install' ? t('up_installFailed') : t('up_downloadFailed')
})
const confirmOpen = computed({ get: () => up.pendingInstall.value !== null, set: (v: boolean) => { if (!v) up.cancelInstall() } })
const reasons = computed(() => (up.pendingInstall.value ?? []).map((b) => t(b === 'jobs' ? 'up_confirmJobs' : 'up_confirmPlayback')).join(' '))
const retry = (): void => { if (up.failure.value?.stage === 'install') up.requestInstall(); else void up.check().then(() => up.download()) }
</script>

<template>
  <div v-if="up.bannerPhase.value" class="update-banner" :class="{ bad: up.bannerPhase.value === 'failed' }" role="status" data-testid="update-banner">
    <Icon :name="up.bannerPhase.value === 'failed' ? 'wifi-off' : 'download'" :size="18" />
    <div class="grow">
      <template v-if="up.bannerPhase.value === 'available'">
        <strong>{{ fill('up_available') }}</strong>
        <details v-if="up.info.value?.notes" class="notes"><summary>{{ t('up_notes') }}</summary><pre dir="auto">{{ up.info.value.notes }}</pre></details>
      </template>
      <template v-else-if="up.bannerPhase.value === 'downloading'">
        <strong>{{ fill('up_downloading') }} <span v-if="pct !== null" dir="ltr">{{ pct }}%</span></strong>
        <progress class="bar" max="100" :value="pct ?? undefined" :aria-label="t('up_progress')" />
      </template>
      <template v-else-if="up.bannerPhase.value === 'ready'">
        <strong>{{ fill('up_ready') }}</strong>
        <details v-if="up.info.value?.notes" class="notes"><summary>{{ t('up_notes') }}</summary><pre dir="auto">{{ up.info.value.notes }}</pre></details>
      </template>
      <strong v-else-if="up.bannerPhase.value === 'installing'">{{ t('up_installing') }}</strong>
      <strong v-else>{{ failureText }}</strong>
    </div>
    <Button v-if="up.bannerPhase.value === 'available'" size="sm" variant="primary" icon="download" data-testid="update-download" @click="up.download()">{{ t('up_download') }}</Button>
    <Button v-if="up.bannerPhase.value === 'ready'" size="sm" variant="primary" icon="refresh" data-testid="update-restart" @click="up.requestInstall()">{{ t('up_restart') }}</Button>
    <Button v-if="up.bannerPhase.value === 'failed'" size="sm" icon="refresh" data-testid="update-retry" @click="retry">{{ t('up_retry') }}</Button>
    <Button v-if="up.bannerPhase.value === 'available' || up.bannerPhase.value === 'ready'" size="sm" variant="ghost" data-testid="update-later" @click="up.postpone()">{{ t('up_later') }}</Button>
  </div>
  <ConfirmDialog v-model:open="confirmOpen" :title="t('up_confirmTitle')" :body="`${reasons} ${t('up_confirmBody')}`" :confirm-label="t('up_restart')" @confirm="up.confirmInstall()" />
</template>

<style scoped>
.update-banner { display: flex; align-items: center; gap: .8rem; margin-top: 1rem; padding: .7rem 1rem; border-radius: var(--r-lg); background: var(--amber-soft); border: 1px solid var(--amber); }
.update-banner.bad { background: var(--danger-bg); border-color: var(--danger); }
.notes { margin-top: .3rem; font-size: .85rem; }
.notes pre { white-space: pre-wrap; max-height: 10rem; overflow: auto; margin: .3rem 0 0; font: inherit; }
.bar { display: block; width: 100%; max-width: 22rem; height: .45rem; margin-top: .35rem; }
</style>
