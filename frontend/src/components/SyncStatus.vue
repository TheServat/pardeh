<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../i18n'
import { syncLine } from '../lib/hub'
import { useHubStatus } from '../lib/hubStatus'
import Icon from './Icon.vue'

/**
 * Header indicator of the Pisheyar Hub sync: shown only while signed in with sync on. A dot marks trouble (red) or work in
 * progress (the icon turns); the details live in Settings, so the icon is a link there. No toasts: it is a status, not an event.
 */
const { status } = useHubStatus()
const visible = computed(() => !!status.value?.signed_in && !!status.value.sync.enabled)
const line = computed(() => (status.value ? syncLine(status.value.sync) : 'hub_st_never'))
const bad = computed(() => line.value === 'hub_st_error')
const label = computed(() => `${t('hub_syncStatus')}: ${t(line.value)}`)
</script>

<template>
  <router-link v-if="visible" to="/settings#set-account" class="icon-btn sync" :class="{ syncing: line === 'hub_st_syncing', bad, off: line === 'hub_st_offline' }"
    :data-tip="label" :aria-label="label" data-testid="sync-status">
    <Icon name="refresh" :size="19" />
    <span v-if="bad" class="dot" aria-hidden="true" />
  </router-link>
</template>

<style scoped>
.sync.off { opacity: .55; }
.sync.syncing :deep(svg) { animation: oly-spin 1.2s linear infinite; }
.dot { position: absolute; inset-block-end: 6px; inset-inline-end: 6px; width: 9px; height: 9px; border-radius: 50%; background: var(--danger); box-shadow: 0 0 0 2px var(--bg); }
@keyframes oly-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .sync.syncing :deep(svg) { animation: none; } }
</style>
