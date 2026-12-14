<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import { t } from '../i18n'
import Button from './Button.vue'

defineProps<{ title: string; left: number }>()
const emit = defineEmits<{ cancel: []; now: [] }>()
const onKey = (e: KeyboardEvent): void => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); emit('cancel') } }
onMounted(() => window.addEventListener('keydown', onKey, true))  // capture: Esc cancels before the player sees it
onBeforeUnmount(() => window.removeEventListener('keydown', onKey, true))
</script>

<template>
  <div class="autoplay-overlay" role="alertdialog" :aria-label="t('ln_upNextIn')" data-testid="autoplay" @click="emit('cancel')">
    <div class="autoplay-box" @click.stop>
      <p class="muted small">{{ t('ln_upNextIn') }} <strong aria-live="polite">{{ left }}</strong> {{ t('ln_seconds') }}</p>
      <p class="autoplay-title">{{ title }}</p>
      <div class="row">
        <Button variant="primary" icon="play" data-testid="autoplay-now" @click="emit('now')">{{ t('ln_playNow') }}</Button>
        <Button icon="close" data-testid="autoplay-cancel" @click="emit('cancel')">{{ t('cancel') }}</Button>
      </div>
      <p class="small muted">{{ t('ln_cancelAutoplay') }}</p>
    </div>
  </div>
</template>
