<script setup lang="ts">
import { t } from '../i18n'
import { internet } from '../lib/connection'
import Icon from './Icon.vue'

/** Inline, calm explanation shown where an online-only feature is unavailable; the feature itself is disabled by the caller. */
</script>

<template>
  <p v-if="internet === 'offline'" class="offline-note small" role="status" data-testid="offline-note"><Icon name="wifi-off" :size="16" /> {{ t('cn_needsInternet') }}</p>
</template>

<style scoped>
.offline-note { display: flex; gap: .5rem; align-items: flex-start; margin: 0; padding: .5rem .75rem; border-radius: var(--r-md); background: var(--amber-soft); color: var(--text); }
.offline-note :deep(.icon) { margin-top: .2rem; color: var(--amber); }
</style>
