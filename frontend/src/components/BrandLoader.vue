<script setup lang="ts">
import { t } from '../i18n'
import BrandMark from './BrandMark.vue'
/** Loading surface: the mark breathes over two ghost subtitle lines that fill in turn. Used while a whole page waits for its data. */
defineProps<{ label?: string }>()
</script>

<template>
  <div class="loader" role="status" aria-live="polite">
    <div class="loader-mark"><BrandMark :size="72" /></div>
    <div class="loader-lines" aria-hidden="true"><i /><i /></div>
    <p class="muted small">{{ label ?? t('ds_loading') }}</p>
  </div>
</template>
