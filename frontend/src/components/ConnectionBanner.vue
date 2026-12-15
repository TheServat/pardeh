<script setup lang="ts">
import { t } from '../i18n'
import { backend, retryNow } from '../lib/connection'
import Button from './Button.vue'
import Icon from './Icon.vue'

/** Calm inline notice while the engine is unreachable. The page below keeps its last loaded data. */
</script>

<template>
  <div v-if="backend === 'disconnected'" class="conn-banner" role="status" data-testid="conn-banner">
    <Icon name="wifi-off" :size="18" />
    <div class="grow"><strong>{{ t('cn_bannerTitle') }}</strong><p class="muted small">{{ t('cn_bannerBody') }}</p></div>
    <Button size="sm" icon="refresh" @click="retryNow">{{ t('cn_retry') }}</Button>
  </div>
</template>

<style scoped>
.conn-banner { display: flex; align-items: center; gap: .8rem; margin-top: 1rem; padding: .7rem 1rem; border-radius: var(--r-lg); background: var(--danger-bg); border: 1px solid var(--danger); }
.conn-banner p { margin: 0; }
</style>
