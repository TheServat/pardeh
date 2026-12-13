<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { t } from '../i18n'
import type { WordPick } from '../learningTypes'
import Button from './Button.vue'

const props = defineProps<{ pick: WordPick; state: 'loading' | 'ready' | 'error'; meaning: string; saved: boolean; saving: boolean; error?: string }>()
const emit = defineEmits<{ save: []; close: []; retry: []; known: [] }>()

const style = computed(() => {  // keep the card inside the viewport
  const w = 300; const left = Math.min(Math.max(8, props.pick.x - w / 2), window.innerWidth - w - 8)
  const below = props.pick.y < window.innerHeight / 2
  return { left: left + 'px', top: below ? props.pick.y + 18 + 'px' : 'auto', bottom: below ? 'auto' : window.innerHeight - props.pick.y + 18 + 'px', width: w + 'px' }
})
const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); emit('close') } }
onMounted(() => window.addEventListener('keydown', onKey, true))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey, true))
</script>

<template>
  <div class="word-pop-backdrop" @pointerdown.self="emit('close')" />
  <div class="word-pop" role="dialog" :aria-label="pick.word" :style="style" data-testid="word-popover" data-no-shortcuts>
    <header>
      <strong dir="ltr" class="word-title">{{ pick.word }}</strong>
      <span class="grow" />
      <Button variant="ghost" size="sm" round icon="close" :label="t('cancel')" @click="emit('close')" />
    </header>
    <p v-if="state === 'loading'" class="muted" aria-busy="true">{{ t('ln_loading') }}</p>
    <p v-else-if="state === 'error'" class="error">{{ error || t('ln_lookupFailed') }} <Button variant="ghost" size="sm" icon="refresh" @click="emit('retry')">{{ t('retry') }}</Button></p>
    <p v-else class="meaning" dir="rtl" data-testid="meaning">{{ meaning }}</p>
    <p class="muted small ctx" dir="ltr">{{ pick.sentence }}</p>
    <footer>
      <Button variant="primary" size="sm" :icon="saved ? 'check' : 'bookmark'" :loading="saving" :disabled="state !== 'ready' || saved" data-testid="save-word" @click="emit('save')">{{ saved ? t('ln_saved') : t('ln_saveWord') }}</Button>
      <Button variant="secondary" size="sm" icon="check" :disabled="state !== 'ready'" data-testid="known-word" @click="emit('known')">{{ t('ln_iKnow') }}</Button>
      <Button variant="ghost" size="sm" icon="vocabulary" to="/vocabulary">{{ t('ln_vocabulary') }}</Button>
    </footer>
  </div>
</template>
